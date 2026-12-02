package com.watchparty.session;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.Set;
import java.util.stream.Collectors;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

// Playback requests must come from WPAserver, which signs users in and names the profile.
// The shared key proves the request came from WPAserver; browsers never receive it.
@Component
public class InternalProfileFilter extends OncePerRequestFilter {
    public static final String PROFILE_ATTRIBUTE = "watchPartyProfile";
    public static final String KEY_HEADER = "X-Watch-Party-Key";
    public static final String PROFILE_HEADER = "X-Watch-Party-Profile";
    private static final int MINIMUM_KEY_LENGTH = 32;

    private final byte[] internalKey;
    private final Set<String> profiles;

    public InternalProfileFilter(
            @Value("${watchparty.internal-key:}") String internalKey,
            @Value("${watchparty.profiles:sheri,instructor_1,instructor_2}") String profiles) {
        this.internalKey = internalKey.strip().getBytes(StandardCharsets.UTF_8);
        this.profiles = Arrays.stream(profiles.split(","))
                .map(String::strip)
                .filter(profile -> !profile.isEmpty()
                        && profile.length() <= WatchPartySession.PROFILE_ID_LENGTH)
                .collect(Collectors.toUnmodifiableSet());
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        String path = request.getRequestURI().substring(request.getContextPath().length());
        return !(path.equals("/sessions") || path.startsWith("/sessions/"));
    }

    @Override
    protected void doFilterInternal(
            HttpServletRequest request,
            HttpServletResponse response,
            FilterChain filterChain) throws ServletException, IOException {
        if (internalKey.length < MINIMUM_KEY_LENGTH) {
            reject(response, HttpStatus.SERVICE_UNAVAILABLE, "Watch Party playback is not configured.");
            return;
        }
        String suppliedKey = request.getHeader(KEY_HEADER);
        if (suppliedKey == null
                || !MessageDigest.isEqual(internalKey, suppliedKey.getBytes(StandardCharsets.UTF_8))) {
            reject(response, HttpStatus.UNAUTHORIZED, "Watch Party playback requires sign-in.");
            return;
        }
        String profile = request.getHeader(PROFILE_HEADER);
        if (profile == null || !profiles.contains(profile)) {
            reject(response, HttpStatus.FORBIDDEN, "Unknown Watch Party profile.");
            return;
        }
        request.setAttribute(PROFILE_ATTRIBUTE, profile);
        filterChain.doFilter(request, response);
    }

    private void reject(HttpServletResponse response, HttpStatus status, String message) throws IOException {
        response.setStatus(status.value());
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.getWriter().write("{\"error\":\"" + message + "\"}");
    }
}

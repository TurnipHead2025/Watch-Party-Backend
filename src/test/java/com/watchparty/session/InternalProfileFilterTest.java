package com.watchparty.session;

import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(WatchPartySessionController.class)
@TestPropertySource(properties = {
        "watchparty.internal-key=test-internal-key-that-is-at-least-32-chars",
        "watchparty.profiles=sheri,instructor_1,instructor_2"})
class InternalProfileFilterTest {
    private static final String KEY = "test-internal-key-that-is-at-least-32-chars";

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private WatchPartySessionService sessionService;

    @Test
    void directRequestsWithoutTheInternalKeyAreRejected() throws Exception {
        mockMvc.perform(get("/sessions").header(InternalProfileFilter.PROFILE_HEADER, "sheri"))
                .andExpect(status().isUnauthorized());
        mockMvc.perform(post("/sessions/production/1/open")
                        .header(InternalProfileFilter.KEY_HEADER, "wrong-key-wrong-key-wrong-key-wrong")
                        .header(InternalProfileFilter.PROFILE_HEADER, "sheri"))
                .andExpect(status().isUnauthorized());
        verifyNoInteractions(sessionService);
    }

    @Test
    void missingOrUnknownProfilesAreRejected() throws Exception {
        mockMvc.perform(get("/sessions").header(InternalProfileFilter.KEY_HEADER, KEY))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/sessions")
                        .header(InternalProfileFilter.KEY_HEADER, KEY)
                        .header(InternalProfileFilter.PROFILE_HEADER, "someone_else"))
                .andExpect(status().isForbidden());
        verifyNoInteractions(sessionService);
    }

    @Test
    void verifiedProfileIsPassedToTheService() throws Exception {
        when(sessionService.getSessions("instructor_1")).thenReturn(List.of());
        when(sessionService.openProduction(anyString(), anyLong())).thenReturn(null);

        mockMvc.perform(get("/sessions")
                        .header(InternalProfileFilter.KEY_HEADER, KEY)
                        .header(InternalProfileFilter.PROFILE_HEADER, "instructor_1"))
                .andExpect(status().isOk());
        mockMvc.perform(post("/sessions/production/3/open")
                        .header(InternalProfileFilter.KEY_HEADER, KEY)
                        .header(InternalProfileFilter.PROFILE_HEADER, "instructor_2"))
                .andExpect(status().isOk());

        verify(sessionService).getSessions("instructor_1");
        verify(sessionService).openProduction("instructor_2", 3L);
    }
}

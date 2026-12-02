// REST endpoints under /sessions: open a production, get next/previous beat, save a sent beat.

package com.watchparty.session;

import java.util.List;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;



// Every route is scoped to the profile verified by InternalProfileFilter.
@RestController
@RequestMapping("/sessions")
public class WatchPartySessionController {
    private static final String PROFILE = InternalProfileFilter.PROFILE_ATTRIBUTE;
    private final WatchPartySessionService watchPartySessionService;    

    public WatchPartySessionController(WatchPartySessionService watchPartySessionService) {
        this.watchPartySessionService = watchPartySessionService;
    }

    //methods

    @GetMapping
    public List<SessionResponse> getSessions(@RequestAttribute(PROFILE) String profileId) {
        return watchPartySessionService.getSessions(profileId);
    }  
    
    @GetMapping("/{id}")
    public SessionResponse getSessionById(
            @RequestAttribute(PROFILE) String profileId,
            @PathVariable("id") Long id) {
        return watchPartySessionService.getSessionById(profileId, id);
    }

    @PostMapping("/production/{productionId}/open")
    public SessionResponse openProduction(
            @RequestAttribute(PROFILE) String profileId,
            @PathVariable("productionId") Long productionId) {
        return watchPartySessionService.openProduction(profileId, productionId);
    }

    @GetMapping("/{id}/next-candidate")
    public ResponseEntity<BeatResponse> nextBeatCandidate(
            @RequestAttribute(PROFILE) String profileId,
            @PathVariable("id") Long id) {
        return watchPartySessionService.nextBeatCandidate(profileId, id)
                .map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.noContent().build());
    }

    @GetMapping("/{id}/previous-candidate")
    public ResponseEntity<BeatResponse> previousBeatCandidate(
            @RequestAttribute(PROFILE) String profileId,
            @PathVariable("id") Long id) {
        return watchPartySessionService.previousBeatCandidate(profileId, id)
                .map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.noContent().build());
    }

    @PostMapping("/{id}/sent")
    public SessionResponse markBeatSent(
            @RequestAttribute(PROFILE) String profileId,
            @PathVariable("id") Long id,
            @RequestBody MarkBeatSentRequest request) {
        return watchPartySessionService.markBeatSent(profileId, id, request.beatId());
    }

    @DeleteMapping("/{id}")
    public void deleteSession(
            @RequestAttribute(PROFILE) String profileId,
            @PathVariable("id") Long id) {
        watchPartySessionService.deleteSession(profileId, id);
    }

}

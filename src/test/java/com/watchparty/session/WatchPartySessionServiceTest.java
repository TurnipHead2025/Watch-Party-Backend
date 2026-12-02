package com.watchparty.session;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.List;
import java.util.Optional;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

import com.watchparty.beat.Beat;
import com.watchparty.production.Production;
import com.watchparty.production.ProductionRepository;
import com.watchparty.scene.Scene;

@ExtendWith(MockitoExtension.class)
class WatchPartySessionServiceTest {
    @Mock
    private WatchPartySessionRepository sessionRepository;

    @Mock
    private ProductionRepository productionRepository;

    @InjectMocks
    private WatchPartySessionService sessionService;

    @Test
    void openingAProductionResumesThatProfilesExistingSession() {
        WatchPartySession existingSession = new WatchPartySession("sheri", new Production());
        when(sessionRepository.findByProfileIdAndProductionId("sheri", 12L))
                .thenReturn(Optional.of(existingSession));

        SessionResponse result = sessionService.openProduction("sheri", 12L);

        assertEquals(existingSession.getProduction().getId(), result.productionId());
        verify(sessionRepository, never()).save(existingSession);
        verify(productionRepository, never()).findById(12L);
    }

    @Test
    void openingAProductionCreatesAnUnstartedSessionOwnedByTheProfile() {
        Production production = new Production();
        when(sessionRepository.findByProfileIdAndProductionId("instructor_1", 12L))
                .thenReturn(Optional.empty());
        when(productionRepository.findById(12L)).thenReturn(Optional.of(production));
        when(sessionRepository.save(any(WatchPartySession.class)))
                .thenAnswer(invocation -> invocation.getArgument(0));

        SessionResponse result = sessionService.openProduction("instructor_1", 12L);

        assertEquals(production.getId(), result.productionId());
        assertEquals(-1, result.currentBeatIndex());
        verify(sessionRepository).save(org.mockito.ArgumentMatchers.argThat(
                session -> "instructor_1".equals(session.getProfileId())
                        && session.getProduction() == production));
    }

    @Test
    void listingSessionsOnlyReturnsTheProfilesRows() {
        WatchPartySession own = new WatchPartySession("instructor_2", new Production());
        when(sessionRepository.findByProfileIdOrderByIdAsc("instructor_2")).thenReturn(List.of(own));

        assertEquals(1, sessionService.getSessions("instructor_2").size());
        verify(sessionRepository, never()).findAll();
    }

    @Test
    void anotherProfilesSessionIsNotFoundForEveryOperation() {
        when(sessionRepository.findByIdAndProfileId(7L, "instructor_2")).thenReturn(Optional.empty());

        List<Runnable> operations = List.of(
                () -> sessionService.getSessionById("instructor_2", 7L),
                () -> sessionService.nextBeatCandidate("instructor_2", 7L),
                () -> sessionService.previousBeatCandidate("instructor_2", 7L),
                () -> sessionService.markBeatSent("instructor_2", 7L, 1L),
                () -> sessionService.deleteSession("instructor_2", 7L));
        for (Runnable operation : operations) {
            ResponseStatusException error = assertThrows(ResponseStatusException.class, operation::run);
            assertEquals(HttpStatus.NOT_FOUND, error.getStatusCode());
        }
        verify(sessionRepository, never()).findById(any());
        verify(sessionRepository, never()).save(any());
        verify(sessionRepository, never()).delete(any());
    }

    @Test
    void askingForNextCandidateDoesNotSaveProgress() {
        Production production = productionWithOneBeat();
        WatchPartySession session = new WatchPartySession("sheri", production);
        when(sessionRepository.findByIdAndProfileId(7L, "sheri")).thenReturn(Optional.of(session));

        BeatResponse result = sessionService.nextBeatCandidate("sheri", 7L).orElseThrow();

        assertEquals("First beat", result.content());
        assertEquals(-1, session.getCurrentBeatIndex());
        verify(sessionRepository, never()).save(session);
    }

    @Test
    void confirmedBeatIsSavedAsTheLastSentPosition() {
        Production production = productionWithOneBeat();
        Beat beat = production.getScenes().get(0).getBeats().get(0);
        WatchPartySession session = new WatchPartySession("sheri", production);
        when(sessionRepository.findByIdAndProfileId(7L, "sheri")).thenReturn(Optional.of(session));
        when(sessionRepository.save(session)).thenReturn(session);

        SessionResponse result = sessionService.markBeatSent("sheri", 7L, beat.getId());

        assertEquals(beat.getContent(), result.currentBeat().content());
        verify(sessionRepository).save(session);
    }

    private Production productionWithOneBeat() {
        Production production = new Production();
        Scene scene = new Scene();
        scene.setProduction(production);
        Beat beat = new Beat("First beat", "", "", "");
        beat.setScene(scene);
        scene.getBeats().add(beat);
        production.getScenes().add(scene);
        return production;
    }
}

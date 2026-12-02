package com.watchparty.beat;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.Optional;

import org.junit.jupiter.api.Test;

class BeatServiceTest {

    @Test
    void updateBeatUpdatesBeatNumber() {
        BeatRepository repository = mock(BeatRepository.class);
        BeatService service = new BeatService(repository);
        Beat existing = new Beat("Existing content", "Existing set", "Existing light", "Existing blocking");
        Beat updated = new Beat("Updated content", "Updated set", "Updated light", "Updated blocking");
        existing.setBeatNumber(0);
        updated.setBeatNumber(2);
        when(repository.findById(7L)).thenReturn(Optional.of(existing));
        when(repository.save(existing)).thenReturn(existing);

        Beat result = service.updateBeat(7L, updated);

        assertSame(existing, result);
        assertEquals(2, result.getBeatNumber());
        verify(repository).save(existing);
    }
}

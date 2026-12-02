package com.watchparty.session;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;

import java.util.ArrayList;
import java.util.List;

import org.junit.jupiter.api.Test;

import com.watchparty.beat.Beat;
import com.watchparty.production.Production;
import com.watchparty.scene.Scene;

class WatchPartySessionTest {

    @Test
    void startsWithoutASentBeat() {
        WatchPartySession session = new WatchPartySession("sheri", productionWithScenes());

        assertEquals(-1, session.getCurrentSceneIndex());
        assertEquals(-1, session.getCurrentBeatIndex());
        assertNull(session.getCurrentBeat());
        assertNull(session.getPreviousBeatCandidate());
    }

    @Test
    void nextCandidateStartsAtTheFirstBeatWithoutChangingSavedPosition() {
        Production production = productionWithScenes();
        WatchPartySession session = new WatchPartySession("sheri", production);
        Beat firstBeat = production.getScenes().get(0).getBeats().get(0);

        assertSame(firstBeat, session.getNextBeatCandidate());
        assertNull(session.getCurrentBeat());
        assertEquals(-1, session.getCurrentBeatIndex());

        session.markBeatSent(firstBeat);
        assertSame(firstBeat, session.getCurrentBeat());
    }

    @Test
    void nextCandidateMovesAcrossScenesAndStopsAtTheLastBeat() {
        Production production = productionWithScenes();
        WatchPartySession session = new WatchPartySession("sheri", production);
        Beat firstBeat = production.getScenes().get(0).getBeats().get(0);
        Beat secondBeat = production.getScenes().get(0).getBeats().get(1);
        Beat finalBeat = production.getScenes().get(2).getBeats().get(0);

        session.markBeatSent(firstBeat);
        assertSame(secondBeat, session.getNextBeatCandidate());
        session.markBeatSent(secondBeat);
        assertSame(finalBeat, session.getNextBeatCandidate());
        session.markBeatSent(finalBeat);

        assertNull(session.getNextBeatCandidate());
        assertSame(finalBeat, session.getCurrentBeat());
    }

    @Test
    void previousCandidateMovesAcrossScenesAndStopsAtTheFirstBeat() {
        Production production = productionWithScenes();
        WatchPartySession session = new WatchPartySession("sheri", production);
        Beat firstBeat = production.getScenes().get(0).getBeats().get(0);
        Beat secondBeat = production.getScenes().get(0).getBeats().get(1);
        Beat finalBeat = production.getScenes().get(2).getBeats().get(0);

        session.markBeatSent(finalBeat);
        assertSame(secondBeat, session.getPreviousBeatCandidate());
        session.markBeatSent(secondBeat);
        assertSame(firstBeat, session.getPreviousBeatCandidate());
        session.markBeatSent(firstBeat);

        assertNull(session.getPreviousBeatCandidate());
        assertSame(firstBeat, session.getCurrentBeat());
    }

    private Production productionWithScenes() {
        Production production = new Production();
        Scene firstScene = new Scene();
        firstScene.setSceneNumber(1);
        firstScene.setProduction(production);
        firstScene.getBeats().add(beat(firstScene, 1));
        firstScene.getBeats().add(beat(firstScene, 2));

        Scene emptyScene = new Scene();
        emptyScene.setSceneNumber(2);
        emptyScene.setProduction(production);

        Scene lastScene = new Scene();
        lastScene.setSceneNumber(3);
        lastScene.setProduction(production);
        lastScene.getBeats().add(beat(lastScene, 1));

        production.setScenes(new ArrayList<>(List.of(firstScene, emptyScene, lastScene)));
        return production;
    }

    private Beat beat(Scene scene, int beatNumber) {
        Beat beat = new Beat("Beat " + beatNumber, "", "", "");
        beat.setBeatNumber(beatNumber);
        beat.setScene(scene);
        return beat;
    }
}

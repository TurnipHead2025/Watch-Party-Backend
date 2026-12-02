package com.watchparty.session;

import java.util.List;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.watchparty.beat.Beat;
import com.watchparty.production.Production;
import com.watchparty.scene.Scene;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;

// One saved bookmark per profile per production.
@Entity
@Table(uniqueConstraints = @UniqueConstraint(
        name = "uk_watch_party_session_profile_production",
        columnNames = {"profile_id", "production_id"}))
public class WatchPartySession {
    public static final int PROFILE_ID_LENGTH = 64;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private long id;

    @Column(name = "profile_id", nullable = false, length = PROFILE_ID_LENGTH)
    private String profileId;

    @ManyToOne(optional = false)
    @JoinColumn(name = "production_id", nullable = false)
    private Production production;

    // Both indexes remain -1 until the first beat is sent.
    private int currentSceneIndex = -1;
    private int currentBeatIndex = -1;

    public WatchPartySession() {
    }

    public WatchPartySession(String profileId, Production production) {
        this.profileId = profileId;
        this.production = production;
    }

    public Beat getNextBeatCandidate() {
        List<Scene> scenes = production.getScenes();
        if (!hasCurrentBeat()) {
            return findFirstBeat(scenes);
        }

        for (int sceneIndex = currentSceneIndex; sceneIndex < scenes.size(); sceneIndex++) {
            List<Beat> beats = scenes.get(sceneIndex).getBeats();
            int firstBeatIndex = sceneIndex == currentSceneIndex ? currentBeatIndex + 1 : 0;
            if (firstBeatIndex < beats.size()) {
                return beats.get(firstBeatIndex);
            }
        }
        return null;
    }

    public Beat getPreviousBeatCandidate() {
        List<Scene> scenes = production.getScenes();
        if (!hasCurrentBeat()) {
            return null;
        }

        for (int sceneIndex = currentSceneIndex; sceneIndex >= 0; sceneIndex--) {
            List<Beat> beats = scenes.get(sceneIndex).getBeats();
            int lastBeatIndex = sceneIndex == currentSceneIndex ? currentBeatIndex - 1 : beats.size() - 1;
            if (lastBeatIndex >= 0) {
                return beats.get(lastBeatIndex);
            }
        }
        return null;
    }

    public void markBeatSent(Beat beat) {
        List<Scene> scenes = production.getScenes();
        for (int sceneIndex = 0; sceneIndex < scenes.size(); sceneIndex++) {
            List<Beat> beats = scenes.get(sceneIndex).getBeats();
            for (int beatIndex = 0; beatIndex < beats.size(); beatIndex++) {
                Beat candidate = beats.get(beatIndex);
                if (candidate == beat || (beat.getId() != 0 && candidate.getId() == beat.getId())) {
                    currentSceneIndex = sceneIndex;
                    currentBeatIndex = beatIndex;
                    return;
                }
            }
        }
        throw new IllegalArgumentException("Beat does not belong to this session's production.");
    }

    public long getId() {
        return id;
    }

    public String getProfileId() {
        return profileId;
    }

    public int getCurrentSceneIndex() {
        return currentSceneIndex;
    }

    public int getCurrentBeatIndex() {
        return currentBeatIndex;
    }

    public Production getProduction() {
        return production;
    }

    public Beat getCurrentBeat() {
        if (!hasCurrentBeat()) {
            return null;
        }
        return production.getScenes().get(currentSceneIndex).getBeats().get(currentBeatIndex);
    }

    @JsonIgnore
    public boolean hasCurrentBeat() {
        if (production == null || currentSceneIndex < 0 || currentBeatIndex < 0) {
            return false;
        }
        List<Scene> scenes = production.getScenes();
        return currentSceneIndex < scenes.size()
                && currentBeatIndex < scenes.get(currentSceneIndex).getBeats().size();
    }

    private Beat findFirstBeat(List<Scene> scenes) {
        for (int sceneIndex = 0; sceneIndex < scenes.size(); sceneIndex++) {
            if (!scenes.get(sceneIndex).getBeats().isEmpty()) {
                return scenes.get(sceneIndex).getBeats().get(0);
            }
        }
        return null;
    }
}

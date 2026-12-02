// The session data sent to the UIs: production, saved position, and current beat.

package com.watchparty.session;

public record SessionResponse(
        long id,
        long productionId,
        String productionTitle,
        int currentSceneIndex,
        int currentBeatIndex,
        BeatResponse currentBeat) {

    public static SessionResponse from(WatchPartySession session) {
        BeatResponse currentBeat = session.getCurrentBeat() == null
                ? null
                : BeatResponse.from(session.getCurrentBeat());
        return new SessionResponse(
                session.getId(),
                session.getProduction().getId(),
                session.getProduction().getTitle(),
                session.getCurrentSceneIndex(),
                session.getCurrentBeatIndex(),
                currentBeat);
    }
}

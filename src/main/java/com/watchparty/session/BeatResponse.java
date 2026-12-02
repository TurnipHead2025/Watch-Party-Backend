// The beat data sent to the UIs (stage notes, content, scene and beat numbers).

package com.watchparty.session;

import com.watchparty.beat.Beat;

public record BeatResponse(
        long id,
        int sceneNumber,
        String sceneTitle,
        int beatNumber,
        String content,
        String setLayout,
        String lighting,
        String blocking) {

    public static BeatResponse from(Beat beat) {
        return new BeatResponse(
                beat.getId(),
                beat.getScene().getSceneNumber(),
                beat.getScene().getTitle(),
                beat.getBeatNumber(),
                beat.getContent(),
                beat.getSetLayout(),
                beat.getLighting(),
                beat.getBlocking());
    }
}

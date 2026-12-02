// Request body for POST /sessions/{id}/sent: which beat the companion received.

package com.watchparty.session;

public record MarkBeatSentRequest(long beatId) {
}

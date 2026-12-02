// Watch Party bookmark logic: open/resume, next/previous candidates, save progress (per profile).

package com.watchparty.session;

import java.util.List;
import java.util.Optional;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import com.watchparty.production.Production;
import com.watchparty.production.ProductionRepository;

@Service
public class WatchPartySessionService {
	private final WatchPartySessionRepository sessionRepository;
	private final ProductionRepository productionRepository;

	public WatchPartySessionService(
			WatchPartySessionRepository sessionRepository,
			ProductionRepository productionRepository) {
		this.sessionRepository = sessionRepository;
		this.productionRepository = productionRepository;
	}

	@Transactional(readOnly = true)
	public List<SessionResponse> getSessions(String profileId) {
		return sessionRepository.findByProfileIdOrderByIdAsc(profileId).stream()
				.map(SessionResponse::from)
				.toList();
	}

	@Transactional(readOnly = true)
	public SessionResponse getSessionById(String profileId, Long id) {
		return SessionResponse.from(findSession(profileId, id));
	}

	@Transactional
	public SessionResponse openProduction(String profileId, Long productionId) {
		WatchPartySession session = sessionRepository.findByProfileIdAndProductionId(profileId, productionId)
				.orElseGet(() -> {
					Production production = productionRepository.findById(productionId)
							.orElseThrow(() -> new ResponseStatusException(
									HttpStatus.NOT_FOUND, "Production not found."));
					return sessionRepository.save(new WatchPartySession(profileId, production));
				});
		return SessionResponse.from(session);
	}

	@Transactional(readOnly = true)
	public Optional<BeatResponse> nextBeatCandidate(String profileId, Long sessionId) {
		WatchPartySession session = findSession(profileId, sessionId);
		return Optional.ofNullable(session.getNextBeatCandidate()).map(BeatResponse::from);
	}

	@Transactional(readOnly = true)
	public Optional<BeatResponse> previousBeatCandidate(String profileId, Long sessionId) {
		WatchPartySession session = findSession(profileId, sessionId);
		return Optional.ofNullable(session.getPreviousBeatCandidate()).map(BeatResponse::from);
	}

	@Transactional
	public SessionResponse markBeatSent(String profileId, Long sessionId, Long beatId) {
		WatchPartySession session = findSession(profileId, sessionId);
		Production production = session.getProduction();
		production.getScenes().stream()
				.flatMap(scene -> scene.getBeats().stream())
				.filter(beat -> beat.getId() == beatId)
				.findFirst()
				.ifPresentOrElse(
						session::markBeatSent,
						() -> {
							throw new ResponseStatusException(
									HttpStatus.BAD_REQUEST, "Beat does not belong to this production.");
						});
		return SessionResponse.from(sessionRepository.save(session));
	}

	@Transactional
	public void deleteSession(String profileId, Long id) {
		sessionRepository.delete(findSession(profileId, id));
	}

	// Another profile's session is reported as missing, so IDs don't reveal ownership.
	private WatchPartySession findSession(String profileId, Long id) {
		return sessionRepository.findByIdAndProfileId(id, profileId)
				.orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Session not found."));
	}
}

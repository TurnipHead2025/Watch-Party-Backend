// Database access for saved Watch Party sessions, looked up by profile.

package com.watchparty.session;

import java.util.List;
import java.util.Optional;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

@Repository
public interface WatchPartySessionRepository extends JpaRepository<WatchPartySession, Long> {
    Optional<WatchPartySession> findByProfileIdAndProductionId(String profileId, Long productionId);

    List<WatchPartySession> findByProfileIdOrderByIdAsc(String profileId);

    Optional<WatchPartySession> findByIdAndProfileId(Long id, String profileId);
}

package org.c20.echo.feedback;

import java.time.Instant;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface SapEndedSessionRepository extends JpaRepository<SapEndedSession, UUID> {
  Optional<SapEndedSession> findBySessionId(UUID sessionId);

  @Query(
      value =
          """
      SELECT request.caller_session_id AS "guestSessionId", session.helper_id AS "helperId",
        session.ended_at AS "endedAt"
      FROM echo.listening_sessions session
      JOIN echo.listening_requests request ON request.id = session.request_id
      WHERE session.id = :id AND request.caller_mode = 'SAP_GUEST'
        AND session.status IN ('TERMINATED', 'INTERRUPTED') AND request.status = 'COMPLETED'
      """,
      nativeQuery = true)
  Optional<CompletedListeningSession> findCompletedListeningSession(@Param("id") UUID id);

  interface CompletedListeningSession {
    UUID getGuestSessionId();

    UUID getHelperId();

    Instant getEndedAt();
  }
}

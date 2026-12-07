package org.c20.echo.feedback;

import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface SapEndedSessionRepository extends JpaRepository<SapEndedSession, UUID> {
  Optional<SapEndedSession> findBySessionId(UUID sessionId);
}

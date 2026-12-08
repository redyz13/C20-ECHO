package org.c20.echo.access;

import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface AuthenticatedSessionRepository extends JpaRepository<AuthenticatedSession, UUID> {
  Optional<AuthenticatedSession> findByTokenDigestAndRevokedAtIsNullAndExpiresAtAfter(
      String tokenDigest, Instant now);

  Optional<AuthenticatedSession> findByIdAndRevokedAtIsNullAndExpiresAtAfter(UUID id, Instant now);

  List<AuthenticatedSession> findAllByAccountIdAndRevokedAtIsNull(UUID accountId);

  void deleteAllByAccountId(UUID accountId);
}

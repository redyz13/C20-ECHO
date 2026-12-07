package org.c20.echo.access;

import java.time.Instant;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface SapGuestSessionRepository extends JpaRepository<SapGuestSession, UUID> {
  Optional<SapGuestSession> findByTokenDigestAndRevokedAtIsNullAndExpiresAtAfter(
      String tokenDigest, Instant now);

  Optional<SapGuestSession> findByIdAndRevokedAtIsNullAndExpiresAtAfter(UUID id, Instant now);
}

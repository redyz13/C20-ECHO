package org.c20.echo.access;

import java.time.Instant;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface SapAdmissionRepository extends JpaRepository<SapAdmission, UUID> {
  Optional<SapAdmission> findByInstallationIdAndIdempotencyKeyDigest(
      UUID installationId, String idempotencyKeyDigest);

  long countByInstallationIdAndAdmittedAtAfter(UUID installationId, Instant admittedAfter);
}

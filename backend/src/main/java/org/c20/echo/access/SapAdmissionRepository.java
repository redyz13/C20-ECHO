package org.c20.echo.access;

import java.time.Instant;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface SapAdmissionRepository extends JpaRepository<SapAdmission, UUID> {
  Optional<SapAdmission> findByInstallationIdAndIdempotencyKeyDigest(
      UUID installationId, String idempotencyKeyDigest);

  // Serialize the same attempt across installations without treating its key as a credential.
  @Query(
      value = "select 1 from pg_advisory_xact_lock(hashtextextended(cast(:digest as text), 0))",
      nativeQuery = true)
  Integer lockAttempt(@Param("digest") String digest);

  boolean existsByIdempotencyKeyDigest(String idempotencyKeyDigest);

  long countByInstallationIdAndAdmittedAtAfter(UUID installationId, Instant admittedAfter);
}

package org.c20.echo.access;

import jakarta.persistence.LockModeType;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface SapInstallationRepository extends JpaRepository<SapInstallation, UUID> {
  @Lock(LockModeType.PESSIMISTIC_WRITE)
  @Query(
      "select installation from SapInstallation installation where installation.credentialDigest = :digest")
  Optional<SapInstallation> findByCredentialDigestForUpdate(@Param("digest") String digest);

  @Lock(LockModeType.PESSIMISTIC_WRITE)
  @Query("select installation from SapInstallation installation where installation.id = :id")
  Optional<SapInstallation> findByIdForUpdate(@Param("id") UUID id);
}

package org.c20.echo.access;

import java.time.Instant;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface PendingAccessRepository extends JpaRepository<PendingAccess, UUID> {
  int deleteByExpiresAtBefore(Instant expiresAt);

  @Modifying
  @Query(
      "update PendingAccess p set p.consumedAt = :now "
          + "where p.id = :id and p.consumedAt is null and p.expiresAt > :now")
  int consumeIfActive(@Param("id") UUID id, @Param("now") Instant now);
}

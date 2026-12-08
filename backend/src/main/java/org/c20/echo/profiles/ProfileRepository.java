package org.c20.echo.profiles;

import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ProfileRepository extends JpaRepository<ProfileEntity, UUID> {
  Optional<ProfileEntity> findByAccountIdAndDeletedAtIsNull(UUID accountId);
}

package org.c20.echo.audit;

import java.util.List;
import java.util.UUID;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;

public interface AuditRepository extends JpaRepository<AuditEntity, UUID> {
  List<AuditEntity> findAllByOrderByRecordedAtDesc(Pageable pageable);
}

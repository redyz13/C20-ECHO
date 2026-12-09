package org.c20.echo.communication;

import jakarta.persistence.LockModeType;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface ListeningSessionRepository extends JpaRepository<ListeningSessionContext, UUID> {
  Optional<ListeningSessionContext> findByRequestId(UUID requestId);

  Optional<ListeningSessionContext> findFirstByHelperIdAndStatus(UUID helperId, String status);

  @Lock(LockModeType.PESSIMISTIC_WRITE)
  @Query("select session from ListeningSessionContext session where session.id = :id")
  Optional<ListeningSessionContext> findForUpdate(@Param("id") UUID id);

  @Query(
      """
      select session.helperId from ListeningSessionContext session
      where session.status = 'ACTIVE' and session.helperId in :helperIds
      """)
  List<UUID> findActiveHelperIds(@Param("helperIds") List<UUID> helperIds);
}

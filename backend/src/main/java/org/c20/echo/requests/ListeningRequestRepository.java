package org.c20.echo.requests;

import jakarta.persistence.LockModeType;
import java.time.Instant;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface ListeningRequestRepository extends JpaRepository<ListeningRequest, UUID> {
  @Lock(LockModeType.PESSIMISTIC_WRITE)
  @Query("select request from ListeningRequest request where request.id = :id")
  Optional<ListeningRequest> findForUpdate(@Param("id") UUID id);

  @Lock(LockModeType.PESSIMISTIC_WRITE)
  @Query(
      """
      select request from ListeningRequest request
      where request.callerReference = :callerReference
        and request.status in :activeStatuses
      """)
  Optional<ListeningRequest> findActiveForCaller(
      @Param("callerReference") String callerReference,
      @Param("activeStatuses") Collection<String> activeStatuses);

  @Query(
      """
      select request.id from ListeningRequest request
      where request.status = 'WAITING'
        and request.overallDeadline <= :now
      order by request.overallDeadline, request.id
      """)
  List<UUID> findWaitingPastOverallDeadline(@Param("now") Instant now);

  @Query(
      """
      select request.id from ListeningRequest request
      where request.status = 'WAITING'
        and request.callerLastSeenAt <= :cutoff
      order by request.callerLastSeenAt, request.id
      """)
  List<UUID> findWaitingWithStaleCaller(@Param("cutoff") Instant cutoff);

  @Query(
      value =
          """
          SELECT category_id AS "categoryId", label
          FROM echo.listening_categories
          WHERE active = TRUE
          ORDER BY category_id
          """,
      nativeQuery = true)
  List<ListeningCategoryRow> findActiveCategories();

  interface ListeningCategoryRow {
    String getCategoryId();

    String getLabel();
  }
}

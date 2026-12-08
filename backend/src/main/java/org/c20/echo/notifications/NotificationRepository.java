package org.c20.echo.notifications;

import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface NotificationRepository extends JpaRepository<NotificationEntity, UUID> {
  @Modifying
  @Query(
      value =
          """
          INSERT INTO echo.notifications
            (id, recipient_id, event_key, notification_type, resource_id, created_at)
          VALUES
            (:id, :recipientId, :eventKey, :notificationType, :resourceId, :createdAt)
          ON CONFLICT (recipient_id, event_key) DO NOTHING
          """,
      nativeQuery = true)
  int insertIfAbsent(
      @Param("id") UUID id,
      @Param("recipientId") String recipientId,
      @Param("eventKey") UUID eventKey,
      @Param("notificationType") String notificationType,
      @Param("resourceId") String resourceId,
      @Param("createdAt") Instant createdAt);

  List<NotificationEntity> findAllByRecipientIdAndWithdrawnAtIsNullOrderByCreatedAtDesc(
      String recipientId);

  @Modifying
  @Query(
      """
      UPDATE NotificationEntity notification
      SET notification.withdrawnAt = :withdrawnAt
      WHERE notification.id = :id
        AND notification.recipientId = :recipientId
        AND notification.withdrawnAt IS NULL
      """)
  int withdraw(
      @Param("id") UUID id,
      @Param("recipientId") String recipientId,
      @Param("withdrawnAt") Instant withdrawnAt);

  @Modifying
  @Query(
      """
      UPDATE NotificationEntity notification
      SET notification.withdrawnAt = :withdrawnAt
      WHERE notification.recipientId = :recipientId
        AND notification.eventKey = :eventKey
        AND notification.withdrawnAt IS NULL
      """)
  int withdrawEvent(
      @Param("recipientId") String recipientId,
      @Param("eventKey") UUID eventKey,
      @Param("withdrawnAt") Instant withdrawnAt);
}

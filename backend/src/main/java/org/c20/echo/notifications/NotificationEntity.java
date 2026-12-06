package org.c20.echo.notifications;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(schema = "echo", name = "notifications")
public class NotificationEntity {
  @Id
  private UUID id;

  @Column(name = "recipient_id", nullable = false, length = 200)
  private String recipientId;

  @Column(name = "event_key", nullable = false)
  private UUID eventKey;

  @Column(name = "notification_type", nullable = false, length = 40)
  private String notificationType;

  @Column(name = "resource_id", length = 128)
  private String resourceId;

  @Column(name = "created_at", nullable = false)
  private Instant createdAt;

  @Column(name = "withdrawn_at")
  private Instant withdrawnAt;

  protected NotificationEntity() {}

  public NotificationEntity(
      UUID id,
      String recipientId,
      UUID eventKey,
      String notificationType,
      String resourceId,
      Instant createdAt) {
    this.id = id;
    this.recipientId = recipientId;
    this.eventKey = eventKey;
    this.notificationType = notificationType;
    this.resourceId = resourceId;
    this.createdAt = createdAt;
  }

  public UUID getId() {
    return id;
  }

  public String getNotificationType() {
    return notificationType;
  }

  public String getResourceId() {
    return resourceId;
  }

  public Instant getCreatedAt() {
    return createdAt;
  }
}

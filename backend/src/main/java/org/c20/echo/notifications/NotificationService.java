package org.c20.echo.notifications;

import java.time.Clock;
import java.util.List;
import java.util.UUID;
import org.c20.echo.config.SecurityConfiguration;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class NotificationService {
  private final NotificationRepository repository;
  private final Clock clock;

  public NotificationService(NotificationRepository repository, Clock clock) {
    this.repository = repository;
    this.clock = clock;
  }

  @Transactional
  public void deliver(
      String recipientId, UUID eventKey, NotificationResponse.Type type, String resourceId) {
    if (recipientId == null || recipientId.isBlank() || recipientId.length() > 200) {
      throw new IllegalArgumentException("Invalid notification recipient");
    }
    if (eventKey == null || type == null || (resourceId != null && resourceId.length() > 128)) {
      throw new IllegalArgumentException("Invalid notification event");
    }
    repository.insertIfAbsent(
        UUID.randomUUID(), recipientId, eventKey, type.name(), resourceId, clock.instant());
  }

  @Transactional(readOnly = true)
  public List<NotificationResponse> listForCurrentRecipient() {
    String recipientId = SecurityConfiguration.requireActor();
    return repository
        .findAllByRecipientIdAndWithdrawnAtIsNullOrderByCreatedAtDesc(recipientId)
        .stream()
        .map(
            notification ->
                new NotificationResponse(
                    notification.getId(),
                    NotificationResponse.Type.valueOf(notification.getNotificationType()),
                    notification.getResourceId(),
                    notification.getCreatedAt()))
        .toList();
  }

  @Transactional
  public void withdrawForCurrentRecipient(UUID notificationId) {
    if (notificationId == null) {
      throw new IllegalArgumentException("Notification ID is required");
    }
    repository.withdraw(notificationId, SecurityConfiguration.requireActor(), clock.instant());
  }

  @Transactional
  public void withdrawEvent(String recipientId, UUID eventKey) {
    if (recipientId == null || recipientId.isBlank() || eventKey == null) {
      throw new IllegalArgumentException("Notification event is invalid");
    }
    repository.withdrawEvent(recipientId, eventKey, clock.instant());
  }
}

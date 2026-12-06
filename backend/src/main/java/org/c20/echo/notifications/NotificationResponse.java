package org.c20.echo.notifications;

import java.time.Instant;
import java.util.UUID;

public record NotificationResponse(
    UUID notificationId, Type type, String resourceId, Instant createdAt) {
  public enum Type {
    MATCHING_PROPOSAL,
    REQUEST_OUTCOME,
    ESCALATION_REQUEST,
    SUPERVISOR_ALERT,
    QUALIFICATION_UPDATE
  }
}

package org.c20.echo.feedback;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "sap_ended_sessions", schema = "echo")
public class SapEndedSession {
  @Id
  @Column(name = "session_id")
  private UUID sessionId;

  @Column(name = "installation_id", nullable = false)
  private UUID installationId;

  @Column(name = "assigned_helper_id", nullable = false)
  private UUID assignedHelperId;

  @Column(name = "ended_at", nullable = false)
  private Instant endedAt;

  protected SapEndedSession() {}

  public SapEndedSession(
      UUID sessionId, UUID installationId, UUID assignedHelperId, Instant endedAt) {
    this.sessionId = sessionId;
    this.installationId = installationId;
    this.assignedHelperId = assignedHelperId;
    this.endedAt = endedAt;
  }

  public UUID getSessionId() {
    return sessionId;
  }

  public UUID getInstallationId() {
    return installationId;
  }

  public UUID getAssignedHelperId() {
    return assignedHelperId;
  }

  public Instant getEndedAt() {
    return endedAt;
  }
}

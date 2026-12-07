package org.c20.echo.feedback;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "sap_abuse_reports", schema = "echo")
public class SapAbuseReport {
  @Id private UUID id;

  @Column(name = "session_id", nullable = false, unique = true)
  private UUID sessionId;

  @Column(name = "installation_id", nullable = false)
  private UUID installationId;

  @Column(name = "reporter_id", nullable = false)
  private UUID reporterId;

  @Column(nullable = false, length = 32)
  private String category;

  @Column(name = "reported_at", nullable = false)
  private Instant reportedAt;

  protected SapAbuseReport() {}

  public SapAbuseReport(
      UUID id,
      UUID sessionId,
      UUID installationId,
      UUID reporterId,
      String category,
      Instant reportedAt) {
    this.id = id;
    this.sessionId = sessionId;
    this.installationId = installationId;
    this.reporterId = reporterId;
    this.category = category;
    this.reportedAt = reportedAt;
  }

  public UUID getId() {
    return id;
  }

  public UUID getSessionId() {
    return sessionId;
  }

  public UUID getInstallationId() {
    return installationId;
  }

  public UUID getReporterId() {
    return reporterId;
  }

  public String getCategory() {
    return category;
  }

  public Instant getReportedAt() {
    return reportedAt;
  }
}

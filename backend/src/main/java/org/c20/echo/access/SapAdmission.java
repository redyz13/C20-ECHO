package org.c20.echo.access;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(
    name = "sap_admissions",
    schema = "echo",
    uniqueConstraints =
        @UniqueConstraint(
            name = "uq_sap_admissions_installation_idempotency",
            columnNames = {"installation_id", "idempotency_key_digest"}))
public class SapAdmission {
  @Id private UUID id;

  @Column(name = "installation_id", nullable = false)
  private UUID installationId;

  @Column(name = "idempotency_key_digest", nullable = false, length = 64)
  private String idempotencyKeyDigest;

  @Column(name = "session_id", nullable = false, unique = true)
  private UUID sessionId;

  @Column(name = "admitted_at", nullable = false)
  private Instant admittedAt;

  protected SapAdmission() {}

  public SapAdmission(
      UUID id,
      UUID installationId,
      String idempotencyKeyDigest,
      UUID sessionId,
      Instant admittedAt) {
    this.id = id;
    this.installationId = installationId;
    this.idempotencyKeyDigest = idempotencyKeyDigest;
    this.sessionId = sessionId;
    this.admittedAt = admittedAt;
  }

  public UUID getId() {
    return id;
  }

  public UUID getInstallationId() {
    return installationId;
  }

  public String getIdempotencyKeyDigest() {
    return idempotencyKeyDigest;
  }

  public UUID getSessionId() {
    return sessionId;
  }

  public Instant getAdmittedAt() {
    return admittedAt;
  }
}

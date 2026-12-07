package org.c20.echo.access;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "sap_installations", schema = "echo")
public class SapInstallation {
  @Id private UUID id;

  @Column(name = "credential_digest", nullable = false, unique = true, length = 64)
  private String credentialDigest;

  @Column(name = "inhibited_at")
  private Instant inhibitedAt;

  @Column(name = "created_at", nullable = false)
  private Instant createdAt;

  protected SapInstallation() {}

  public SapInstallation(UUID id, String credentialDigest, Instant createdAt) {
    this.id = id;
    this.credentialDigest = credentialDigest;
    this.createdAt = createdAt;
  }

  public UUID getId() {
    return id;
  }

  public String getCredentialDigest() {
    return credentialDigest;
  }

  public Instant getInhibitedAt() {
    return inhibitedAt;
  }

  public Instant getCreatedAt() {
    return createdAt;
  }

  public void inhibit(Instant now) {
    if (inhibitedAt == null) {
      inhibitedAt = now;
    }
  }
}

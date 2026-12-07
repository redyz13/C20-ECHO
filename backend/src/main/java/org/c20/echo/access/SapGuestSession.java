package org.c20.echo.access;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "sap_guest_sessions", schema = "echo")
public class SapGuestSession {
  @Id private UUID id;

  @Column(name = "installation_id", nullable = false)
  private UUID installationId;

  @Column(name = "token_digest", nullable = false, unique = true, length = 64)
  private String tokenDigest;

  @Column(name = "csrf_token", nullable = false, length = 64)
  private String csrfToken;

  @Column(name = "created_at", nullable = false)
  private Instant createdAt;

  @Column(name = "expires_at", nullable = false)
  private Instant expiresAt;

  @Column(name = "revoked_at")
  private Instant revokedAt;

  protected SapGuestSession() {}

  public SapGuestSession(
      UUID id,
      UUID installationId,
      String tokenDigest,
      String csrfToken,
      Instant createdAt,
      Instant expiresAt) {
    this.id = id;
    this.installationId = installationId;
    this.tokenDigest = tokenDigest;
    this.csrfToken = csrfToken;
    this.createdAt = createdAt;
    this.expiresAt = expiresAt;
  }

  public UUID getId() {
    return id;
  }

  public UUID getInstallationId() {
    return installationId;
  }

  public String getTokenDigest() {
    return tokenDigest;
  }

  public String getCsrfToken() {
    return csrfToken;
  }

  public Instant getExpiresAt() {
    return expiresAt;
  }

  public Instant getRevokedAt() {
    return revokedAt;
  }

  public void rotateCredential(String tokenDigest, String csrfToken) {
    this.tokenDigest = tokenDigest;
    this.csrfToken = csrfToken;
  }

  public void revoke(Instant now) {
    if (revokedAt == null) {
      revokedAt = now;
    }
  }
}

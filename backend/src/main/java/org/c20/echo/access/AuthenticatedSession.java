package org.c20.echo.access;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "authenticated_sessions", schema = "echo")
public class AuthenticatedSession {
  @Id private UUID id;

  @Column(name = "account_id", nullable = false)
  private UUID accountId;

  @Column(name = "token_digest", nullable = false, unique = true, length = 64)
  private String tokenDigest;

  @Column(name = "csrf_token", nullable = false, length = 64)
  private String csrfToken;

  @Column(nullable = false, length = 16)
  private String role;

  @Column(name = "age_category", nullable = false, length = 16)
  private String ageCategory;

  @Column(nullable = false, length = 16)
  private String mode;

  @Column(name = "created_at", nullable = false)
  private Instant createdAt;

  @Column(name = "expires_at", nullable = false)
  private Instant expiresAt;

  @Column(name = "revoked_at")
  private Instant revokedAt;

  protected AuthenticatedSession() {}

  public AuthenticatedSession(
      UUID id,
      UUID accountId,
      String tokenDigest,
      String csrfToken,
      String role,
      String ageCategory,
      String mode,
      Instant createdAt,
      Instant expiresAt) {
    this.id = id;
    this.accountId = accountId;
    this.tokenDigest = tokenDigest;
    this.csrfToken = csrfToken;
    this.role = role;
    this.ageCategory = ageCategory;
    this.mode = mode;
    this.createdAt = createdAt;
    this.expiresAt = expiresAt;
  }

  public UUID getId() {
    return id;
  }

  public UUID getAccountId() {
    return accountId;
  }

  public String getTokenDigest() {
    return tokenDigest;
  }

  public String getCsrfToken() {
    return csrfToken;
  }

  public String getRole() {
    return role;
  }

  public String getAgeCategory() {
    return ageCategory;
  }

  public String getMode() {
    return mode;
  }

  public Instant getExpiresAt() {
    return expiresAt;
  }

  public Instant getRevokedAt() {
    return revokedAt;
  }

  public void revoke(Instant now) {
    if (revokedAt == null) {
      revokedAt = now;
    }
  }
}

package org.c20.echo.access;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import org.c20.echo.security.AuthenticatedEncryptionService.EncryptedValue;

@Entity
@Table(name = "pending_access", schema = "echo")
public class PendingAccess {
  @Id private UUID id;

  @Column(name = "subject_digest", nullable = false, length = 64)
  private String subjectDigest;

  @Column(name = "binding_digest", nullable = false, length = 64)
  private String bindingDigest;

  @Column(name = "role", nullable = false, length = 16)
  private String role;

  @Column(name = "age_category", nullable = false, length = 16)
  private String ageCategory;

  @Column(name = "identity_format", nullable = false, length = 32)
  private String identityFormat;

  @Column(name = "identity_key_version", nullable = false, length = 32)
  private String identityKeyVersion;

  @Column(name = "identity_nonce", nullable = false, length = 32)
  private String identityNonce;

  @Column(name = "identity_ciphertext", nullable = false, columnDefinition = "text")
  private String identityCiphertext;

  @Column(name = "consent_format", nullable = false, length = 32)
  private String consentFormat;

  @Column(name = "consent_key_version", nullable = false, length = 32)
  private String consentKeyVersion;

  @Column(name = "consent_nonce", nullable = false, length = 32)
  private String consentNonce;

  @Column(name = "consent_ciphertext", nullable = false, columnDefinition = "text")
  private String consentCiphertext;

  @Column(name = "expires_at", nullable = false)
  private Instant expiresAt;

  @Column(name = "consumed_at")
  private Instant consumedAt;

  protected PendingAccess() {}

  public PendingAccess(
      UUID id,
      String subjectDigest,
      String bindingDigest,
      String role,
      String ageCategory,
      String identityFormat,
      String identityKeyVersion,
      String identityNonce,
      String identityCiphertext,
      String consentFormat,
      String consentKeyVersion,
      String consentNonce,
      String consentCiphertext,
      Instant expiresAt) {
    this.id = id;
    this.subjectDigest = subjectDigest;
    this.bindingDigest = bindingDigest;
    this.role = role;
    this.ageCategory = ageCategory;
    this.identityFormat = identityFormat;
    this.identityKeyVersion = identityKeyVersion;
    this.identityNonce = identityNonce;
    this.identityCiphertext = identityCiphertext;
    this.consentFormat = consentFormat;
    this.consentKeyVersion = consentKeyVersion;
    this.consentNonce = consentNonce;
    this.consentCiphertext = consentCiphertext;
    this.expiresAt = expiresAt;
  }

  public UUID getId() {
    return id;
  }

  public String getSubjectDigest() {
    return subjectDigest;
  }

  public String getBindingDigest() {
    return bindingDigest;
  }

  public String getRole() {
    return role;
  }

  public String getAgeCategory() {
    return ageCategory;
  }

  public Instant getExpiresAt() {
    return expiresAt;
  }

  public EncryptedValue identityEnvelope() {
    return new EncryptedValue(
        identityFormat, identityKeyVersion, identityNonce, identityCiphertext);
  }

  public EncryptedValue consentEnvelope() {
    return new EncryptedValue(consentFormat, consentKeyVersion, consentNonce, consentCiphertext);
  }
}

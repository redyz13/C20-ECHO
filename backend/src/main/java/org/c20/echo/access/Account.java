package org.c20.echo.access;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import org.c20.echo.security.AuthenticatedEncryptionService.EncryptedValue;

@Entity
@Table(name = "accounts", schema = "echo")
public class Account {
  @Id private UUID id;

  @Column(name = "identity_digest", nullable = false, unique = true, length = 64)
  private String identityDigest;

  @Column(nullable = false, length = 16)
  private String role;

  @Column(name = "entity_code", length = 40)
  private String entityCode;

  @Column(name = "age_category", length = 16)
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

  @Column(name = "created_at", nullable = false)
  private Instant createdAt;

  protected Account() {}

  public Account(
      UUID id,
      String identityDigest,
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
      Instant createdAt) {
    this.id = id;
    this.identityDigest = identityDigest;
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
    this.createdAt = createdAt;
  }

  public UUID getId() {
    return id;
  }

  public String getIdentityDigest() {
    return identityDigest;
  }

  public String getRole() {
    return role;
  }

  public String getEntityCode() {
    return entityCode;
  }

  public void setEntityCode(String entityCode) {
    this.entityCode = entityCode;
  }

  public String getAgeCategory() {
    return ageCategory;
  }

  public Instant getCreatedAt() {
    return createdAt;
  }

  public EncryptedValue identityEnvelope() {
    return new EncryptedValue(
        identityFormat, identityKeyVersion, identityNonce, identityCiphertext);
  }

  public EncryptedValue consentEnvelope() {
    return new EncryptedValue(consentFormat, consentKeyVersion, consentNonce, consentCiphertext);
  }

  public void anonymize(String replacementDigest) {
    identityDigest = replacementDigest;
    identityCiphertext = "";
    consentCiphertext = "";
    entityCode = null;
    ageCategory = null;
    role = "DELETED";
  }
}

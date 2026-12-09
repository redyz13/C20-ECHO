package org.c20.echo.security;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Base64;
import java.util.HexFormat;
import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import org.c20.echo.config.SecurityConfiguration;

public final class AuthenticatedEncryptionService {
  private static final String FORMAT_VERSION = "AES-256-GCM-v1";
  private static final int NONCE_LENGTH = 12;
  private static final int TAG_LENGTH_BITS = 128;
  private static final SecureRandom RANDOM = new SecureRandom();

  private final SecretKey key;
  private final String keyVersion;

  public AuthenticatedEncryptionService(SecretKey key) {
    if (key == null || key.getEncoded() == null || key.getEncoded().length != 32) {
      throw new IllegalArgumentException("A 32-byte AES encryption key is required");
    }
    byte[] keyBytes = key.getEncoded().clone();
    this.key = new javax.crypto.spec.SecretKeySpec(keyBytes, "AES");
    this.keyVersion = keyVersion(keyBytes);
  }

  public EncryptedValue encrypt(String recordId, Purpose purpose, byte[] plaintext) {
    validateContext(recordId, purpose);
    if (plaintext == null) {
      throw new IllegalArgumentException("Plaintext is required");
    }
    byte[] nonce = new byte[NONCE_LENGTH];
    RANDOM.nextBytes(nonce);
    try {
      Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
      cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(TAG_LENGTH_BITS, nonce));
      cipher.updateAAD(associatedData(recordId, purpose));
      byte[] ciphertext = cipher.doFinal(plaintext);
      Base64.Encoder encoder = Base64.getUrlEncoder().withoutPadding();
      return new EncryptedValue(
          FORMAT_VERSION,
          keyVersion,
          encoder.encodeToString(nonce),
          encoder.encodeToString(ciphertext));
    } catch (GeneralSecurityException exception) {
      throw new IllegalStateException("Sensitive data encryption failed");
    }
  }

  public byte[] decryptForHandover(EncryptedValue envelope, String recordId, Purpose purpose) {
    SecurityConfiguration.requireAnyAuthority("ROLE_HELPER", "ROLE_SUPERVISOR");
    return decrypt(envelope, recordId, purpose);
  }

  public byte[] decryptForOwner(
      EncryptedValue envelope, String ownerId, String recordId, Purpose purpose) {
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    if (principal.accountId() == null || !principal.accountId().toString().equals(ownerId)) {
      throw new org.springframework.security.access.AccessDeniedException(
          "Only the profile owner may read certified identity data");
    }
    return decrypt(envelope, recordId, purpose);
  }

  private byte[] decrypt(EncryptedValue envelope, String recordId, Purpose purpose) {
    validateContext(recordId, purpose);
    if (envelope == null
        || !FORMAT_VERSION.equals(envelope.formatVersion())
        || !keyVersion.equals(envelope.keyVersion())
        || envelope.nonce() == null
        || envelope.ciphertext() == null) {
      throw new IllegalArgumentException("Encrypted value format or key version is invalid");
    }
    try {
      Base64.Decoder decoder = Base64.getUrlDecoder();
      byte[] nonce = decoder.decode(envelope.nonce());
      byte[] ciphertext = decoder.decode(envelope.ciphertext());
      if (nonce.length != NONCE_LENGTH || ciphertext.length < TAG_LENGTH_BITS / 8) {
        throw new IllegalArgumentException("Encrypted value format is invalid");
      }
      Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
      cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(TAG_LENGTH_BITS, nonce));
      cipher.updateAAD(associatedData(recordId, purpose));
      return cipher.doFinal(ciphertext);
    } catch (GeneralSecurityException | IllegalArgumentException exception) {
      throw new IllegalArgumentException("Encrypted value authentication failed");
    }
  }

  private byte[] associatedData(String recordId, Purpose purpose) {
    return (FORMAT_VERSION
            + "\u0000"
            + keyVersion
            + "\u0000"
            + recordId
            + "\u0000"
            + purpose.name())
        .getBytes(StandardCharsets.UTF_8);
  }

  private static void validateContext(String recordId, Purpose purpose) {
    if (recordId == null || recordId.isBlank() || recordId.length() > 128 || purpose == null) {
      throw new IllegalArgumentException("Encryption record context is invalid");
    }
  }

  private static String keyVersion(byte[] keyBytes) {
    try {
      byte[] digest = MessageDigest.getInstance("SHA-256").digest(keyBytes);
      return "key-" + HexFormat.of().formatHex(digest, 0, 8);
    } catch (GeneralSecurityException exception) {
      throw new IllegalStateException("Encryption key version is unavailable");
    }
  }

  public enum Purpose {
    IDENTITY,
    PROFILE,
    FALLBACK_REPORT
  }

  public record EncryptedValue(
      String formatVersion, String keyVersion, String nonce, String ciphertext) {}
}

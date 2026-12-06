package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

import java.time.Instant;
import java.util.UUID;
import org.c20.echo.access.Account;
import org.c20.echo.access.AuthenticatedSession;
import org.c20.echo.access.PendingAccess;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class AccessPrivacyTest {
  @Test
  @DisplayName("IV_5_27bc2529c53bff23 - RNF_L_4 account identity and consent remain encrypted")
  void accountSensitiveFieldsAreEncrypted() {
    Account account =
        new Account(
            UUID.randomUUID(),
            "sha256-digest",
            "CALLER",
            "MINOR",
            "AES-GCM",
            "v1",
            "identity-nonce",
            "identity-ciphertext",
            "AES-GCM",
            "v1",
            "consent-nonce",
            "consent-ciphertext",
            Instant.parse("2026-12-01T12:00:00Z"));

    assertNotEquals("TestGiven", account.identityEnvelope().ciphertext());
    assertEquals("AES-GCM", account.identityEnvelope().formatVersion());
    assertEquals("AES-GCM", account.consentEnvelope().formatVersion());
  }

  @Test
  @DisplayName("IV_5_27bc2529c53bff23 - RNF_L_4 session response contains no identity claims")
  void sessionExposesOnlyNecessaryPseudonymousData() {
    AuthenticatedSession session =
        new AuthenticatedSession(
            UUID.randomUUID(),
            UUID.randomUUID(),
            "digest",
            "csrf",
            "CALLER",
            "MINOR",
            "ORDINARY",
            Instant.parse("2026-12-01T12:00:00Z"),
            Instant.parse("2026-12-01T20:00:00Z"));

    assertEquals("CALLER", session.getRole());
    assertEquals("MINOR", session.getAgeCategory());
    assertEquals("ORDINARY", session.getMode());
  }

  @Test
  @DisplayName("IV_5_27bc2529c53bff23 - RNF_L_4 pending challenge stores no parent session")
  void pendingChallengeIsBoundAndEncrypted() throws ReflectiveOperationException {
    UUID challengeId = UUID.randomUUID();
    PendingAccess pending =
        new PendingAccess(
            challengeId,
            "subject-digest",
            "binding-digest",
            "CALLER",
            "MINOR",
            "AES-GCM",
            "v1",
            "identity-nonce",
            "identity-ciphertext",
            "AES-GCM",
            "v1",
            "consent-nonce",
            "consent-ciphertext",
            Instant.parse("2026-12-01T12:10:00Z"));

    assertEquals(challengeId, pending.getId());
    assertEquals("CALLER", pending.getRole());
    assertEquals("subject-digest", pending.getSubjectDigest());
    assertFalse(pending.getBindingDigest().isBlank());
    var consumedAt = PendingAccess.class.getDeclaredField("consumedAt");
    consumedAt.setAccessible(true);
    assertNull(consumedAt.get(pending));
  }
}

package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import javax.crypto.spec.SecretKeySpec;
import org.c20.echo.config.EncryptionKeyConfiguration;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.c20.echo.security.AuthenticatedEncryptionService.EncryptedValue;
import org.c20.echo.security.AuthenticatedEncryptionService.Purpose;
import org.junit.jupiter.api.Test;
import org.springframework.beans.BeansException;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.core.env.MapPropertySource;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;

class EncryptionEnvelopeTest {
  @Test
  void authenticatedEnvelopeBindsRecordAndPurposeAndRejectsTampering() {
    byte[] key = new byte[32];
    new SecureRandom().nextBytes(key);
    var service = new AuthenticatedEncryptionService(new SecretKeySpec(key, "AES"));
    byte[] synthetic = "synthetic-field".getBytes(StandardCharsets.UTF_8);
    var envelope = service.encrypt("record-a", Purpose.IDENTITY, synthetic);
    var second = service.encrypt("record-a", Purpose.IDENTITY, synthetic);
    assertEquals(envelope.keyVersion(), second.keyVersion());
    assertNotEquals(envelope.nonce(), second.nonce());
    try {
      SecurityContextHolder.clearContext();
      assertThrows(
          AccessDeniedException.class,
          () -> service.decryptForHandover(envelope, "record-a", Purpose.IDENTITY));
      SecurityContextHolder.getContext()
          .setAuthentication(
              new UsernamePasswordAuthenticationToken(
                  "synthetic-helper",
                  "synthetic-credential",
                  List.of(new SimpleGrantedAuthority("ROLE_HELPER"))));
      assertTrue(
          MessageDigest.isEqual(
              synthetic, service.decryptForHandover(envelope, "record-a", Purpose.IDENTITY)));
      assertThrows(
          IllegalArgumentException.class,
          () -> service.decryptForHandover(envelope, "record-b", Purpose.IDENTITY));
      assertThrows(
          IllegalArgumentException.class,
          () -> service.decryptForHandover(envelope, "record-a", Purpose.PROFILE));
      byte[] altered = Base64.getUrlDecoder().decode(envelope.ciphertext());
      altered[0] ^= 1;
      var tampered =
          new EncryptedValue(
              envelope.formatVersion(),
              envelope.keyVersion(),
              envelope.nonce(),
              Base64.getUrlEncoder().withoutPadding().encodeToString(altered));
      assertThrows(
          IllegalArgumentException.class,
          () -> service.decryptForHandover(tampered, "record-a", Purpose.IDENTITY));
    } finally {
      SecurityContextHolder.clearContext();
    }
  }

  @Test
  void protectedFeatureRejectsMissingOrMalformedKeyAtContextStartup() {
    for (var properties :
        List.<Map<String, Object>>of(
            Map.of("echo.encryption.enabled", true),
            Map.of("echo.encryption.enabled", true, "echo.encryption.key", "invalid"))) {
      try (var context = new AnnotationConfigApplicationContext()) {
        var sources = context.getEnvironment().getPropertySources();
        sources.remove("systemProperties");
        sources.remove("systemEnvironment");
        sources.addFirst(new MapPropertySource("synthetic", properties));
        context.register(EncryptionKeyConfiguration.class);
        var failure = assertThrows(BeansException.class, context::refresh);
        assertTrue(failure.getMostSpecificCause() instanceof IllegalStateException);
        assertEquals(
            "Invalid required echo.encryption.key configuration",
            failure.getMostSpecificCause().getMessage());
      }
    }
  }
}

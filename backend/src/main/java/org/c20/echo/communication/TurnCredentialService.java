package org.c20.echo.communication;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.List;
import java.util.UUID;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

@Service
class TurnCredentialService {
  private final Clock clock;
  private final List<String> urls;
  private final String secret;
  private final Duration lifetime;

  TurnCredentialService(
      Clock clock,
      @Value("${ECHO_TURN_URL:}") String urls,
      @Value("${echo.turn.shared-secret:}") String secret,
      @Value("${echo.turn.credential-lifetime:PT10M}") Duration lifetime) {
    this.clock = clock;
    this.urls =
        List.of(urls.split(",")).stream().map(String::strip).filter(s -> !s.isEmpty()).toList();
    this.secret = secret;
    this.lifetime = lifetime;
  }

  Credentials issue(UUID sessionId, String side) {
    if (secret.isBlank() || urls.isEmpty() || lifetime.isNegative() || lifetime.isZero()) {
      throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "TURN unavailable");
    }
    Instant expiry = clock.instant().plus(lifetime);
    String username = expiry.getEpochSecond() + ":" + sessionId + ":" + side;
    try {
      Mac hmac = Mac.getInstance("HmacSHA1");
      hmac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA1"));
      String credential =
          Base64.getEncoder()
              .encodeToString(hmac.doFinal(username.getBytes(StandardCharsets.UTF_8)));
      return new Credentials(List.of(new IceServer(urls, username, credential)), expiry);
    } catch (GeneralSecurityException unavailable) {
      throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "TURN unavailable");
    }
  }

  record Credentials(List<IceServer> iceServers, Instant expiresAt) {}

  record IceServer(List<String> urls, String username, String credential) {}
}

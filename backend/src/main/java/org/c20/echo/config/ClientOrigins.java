package org.c20.echo.config;

import java.net.URI;
import java.util.List;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties("echo.client")
public record ClientOrigins(List<String> allowedOrigins, boolean allowLoopbackHttp) {
  public ClientOrigins {
    allowedOrigins = allowedOrigins == null ? List.of() : List.copyOf(allowedOrigins);
    allowedOrigins.forEach(origin -> validateOrigin(origin, allowLoopbackHttp));
  }

  private static void validateOrigin(String origin, boolean allowLoopbackHttp) {
    URI uri = URI.create(origin);
    if (uri.getHost() == null
        || uri.getRawUserInfo() != null
        || !uri.getRawPath().isEmpty()
        || uri.getRawQuery() != null
        || uri.getRawFragment() != null
        || uri.getPort() > 65535) {
      throw new IllegalArgumentException("Client origins must be explicit origins without paths");
    }
    boolean loopback = List.of("localhost", "127.0.0.1", "[::1]").contains(uri.getHost());
    if (!"https".equals(uri.getScheme())
        && !("http".equals(uri.getScheme()) && loopback && allowLoopbackHttp)) {
      throw new IllegalArgumentException(
          "Client origins require HTTPS outside loopback development");
    }
  }
}

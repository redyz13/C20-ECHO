package org.c20.echo.config;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

class ClientOriginsTest {
  @Test
  void copiesTheExplicitHttpsAllowlist() {
    List<String> supplied = new ArrayList<>(List.of("https://example.test"));
    ClientOrigins origins = new ClientOrigins(supplied, false);
    supplied.clear();
    assertEquals(List.of("https://example.test"), origins.allowedOrigins());
  }

  @Test
  void acceptsHttpOnlyInExplicitLoopbackDevelopment() {
    assertThrows(
        IllegalArgumentException.class,
        () -> new ClientOrigins(List.of("http://localhost:3000"), false));
    ClientOrigins development = new ClientOrigins(List.of("http://localhost:3000"), true);
    assertEquals(List.of("http://localhost:3000"), development.allowedOrigins());
  }

  @ParameterizedTest
  @ValueSource(
      strings = {
        "*",
        "https://example.test/below-origin",
        "https://name@example.test",
        "https://example.test?mode=1",
        "https://example.test#fragment",
        "http://remote.example.test",
        "http://localhost.remote.example.test",
        "https://example.test:65536"
      })
  void rejectsInvalidOriginsEvenInDevelopment(String origin) {
    assertThrows(IllegalArgumentException.class, () -> new ClientOrigins(List.of(origin), true));
  }
}

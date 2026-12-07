package org.c20.echo.profiles;

import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties("echo.retention")
public record RetentionPolicy(Map<String, Duration> categories) {
  public RetentionPolicy {
    categories = categories == null ? Map.of() : Map.copyOf(categories);
    if (categories.values().stream().anyMatch(Duration::isNegative)) {
      throw new IllegalArgumentException("Retention durations cannot be negative");
    }
  }

  public Duration durationFor(String category) {
    return categories.get(category);
  }

  public Instant expiresAt(String category, Instant recordedAt) {
    Duration duration = durationFor(category);
    return duration == null ? null : recordedAt.plus(duration);
  }

  public String downstreamBoundary() {
    return "Session, feedback and escalation data are deleted by their owning subsystems.";
  }
}

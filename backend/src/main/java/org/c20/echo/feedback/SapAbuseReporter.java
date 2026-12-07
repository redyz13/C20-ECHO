package org.c20.echo.feedback;

import java.util.UUID;

public interface SapAbuseReporter {
  UUID report(UUID sessionId, AbuseCategory category);

  enum AbuseCategory {
    SUSPECTED_MISUSE
  }
}

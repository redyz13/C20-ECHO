package org.c20.echo.communication;

import java.time.Instant;
import java.util.UUID;

public interface SessionStateEventPublisher {
  void publish(SessionStateEvent event);

  record SessionStateEvent(
      UUID sessionId, State previousState, State currentState, Instant occurredAt) {}

  enum State {
    ACTIVE,
    TERMINATED,
    INTERRUPTED
  }
}

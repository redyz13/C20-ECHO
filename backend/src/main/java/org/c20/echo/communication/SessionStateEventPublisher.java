package org.c20.echo.communication;

import java.time.Instant;
import java.util.UUID;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.stereotype.Component;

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

@Component
final class SpringSessionStateEventPublisher implements SessionStateEventPublisher {
  private final ApplicationEventPublisher events;

  SpringSessionStateEventPublisher(ApplicationEventPublisher events) {
    this.events = events;
  }

  @Override
  public void publish(SessionStateEvent event) {
    events.publishEvent(event);
  }
}

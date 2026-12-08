package org.c20.echo.communication;

import java.time.Instant;
import java.util.UUID;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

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
    if (!TransactionSynchronizationManager.isSynchronizationActive()) {
      events.publishEvent(event);
      return;
    }
    TransactionSynchronizationManager.registerSynchronization(
        new TransactionSynchronization() {
          @Override
          public void afterCommit() {
            events.publishEvent(event);
          }
        });
  }
}

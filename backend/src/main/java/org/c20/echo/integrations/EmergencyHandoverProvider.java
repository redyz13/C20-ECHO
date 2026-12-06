package org.c20.echo.integrations;

import java.util.concurrent.CompletionStage;

public interface EmergencyHandoverProvider {
  CompletionStage<HandoverResult> transfer();

  enum Status {
    CONFIRMED,
    PENDING,
    ERROR
  }

  record HandoverResult(Status status) {}
}

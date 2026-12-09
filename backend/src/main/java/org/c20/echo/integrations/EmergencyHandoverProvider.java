package org.c20.echo.integrations;

import java.util.concurrent.CompletionStage;

public interface EmergencyHandoverProvider {
  CompletionStage<HandoverResult> transfer();

  default CompletionStage<HandoverResult> transfer(MinimumInformation information) {
    return transfer();
  }

  record MinimumInformation(
      String ageCategory, String pseudonym, String simulatedRegion, String relevantDescription) {}

  enum Status {
    CONFIRMED,
    PENDING,
    ERROR
  }

  record HandoverResult(Status status) {}
}

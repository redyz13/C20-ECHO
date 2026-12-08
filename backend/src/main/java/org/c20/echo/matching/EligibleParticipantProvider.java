package org.c20.echo.matching;

import java.time.Instant;
import java.util.List;
import java.util.concurrent.CompletionStage;

public interface EligibleParticipantProvider {
  CompletionStage<List<EligibleParticipant>> findEligible(EligibilityCriteria criteria);

  record EligibilityCriteria(
      String requestId, List<String> categoryIds, boolean acceptsMinorCaller, Instant at) {}

  record EligibleParticipant(String participantId) {}
}

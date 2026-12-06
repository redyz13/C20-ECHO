package org.c20.echo.matching;

import java.util.List;
import java.util.concurrent.CompletionStage;

public interface EligibleParticipantProvider {
  CompletionStage<List<EligibleParticipant>> findEligible(EligibilityCriteria criteria);

  record EligibilityCriteria(String requestId, boolean acceptsMinorCaller) {}

  record EligibleParticipant(String participantId, String displayNickname) {}
}

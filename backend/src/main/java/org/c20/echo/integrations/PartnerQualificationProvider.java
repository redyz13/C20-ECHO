package org.c20.echo.integrations;

import java.util.concurrent.CompletionStage;

public interface PartnerQualificationProvider {
  CompletionStage<QualificationResult> verify(QualificationRole role);

  default CompletionStage<QualificationResult> verify(
      QualificationRole role, String partnerCode, String qualificationCode) {
    return java.util.concurrent.CompletableFuture.completedFuture(new QualificationResult(false));
  }

  enum QualificationRole {
    HELPER,
    SUPERVISOR
  }

  record QualificationResult(boolean qualified) {}
}

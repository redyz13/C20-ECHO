package org.c20.echo.integrations;

import java.util.concurrent.CompletionStage;

public interface PartnerQualificationProvider {
  CompletionStage<QualificationResult> verify(QualificationRole role);

  enum QualificationRole {
    HELPER,
    SUPERVISOR
  }

  record QualificationResult(boolean qualified) {}
}

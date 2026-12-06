package org.c20.echo.feedback;

import java.util.OptionalDouble;

public interface FeedbackAffinityProvider {
  OptionalDouble affinityFor(String callerReference, String helperReference);
}

package org.c20.echo.requests;

public final class UnassignedRequestState extends ListeningRequestState {
  @Override
  String status() {
    return "UNASSIGNED";
  }
}

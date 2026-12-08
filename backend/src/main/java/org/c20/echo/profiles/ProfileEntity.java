package org.c20.echo.profiles;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "profiles", schema = "echo")
public class ProfileEntity {
  @Id
  @Column(name = "account_id")
  private UUID accountId;

  @Column(name = "display_nickname", nullable = false, length = 40)
  private String displayNickname;

  @Column(nullable = false, length = 20)
  private String locale;

  @Column(name = "deleted_at")
  private Instant deletedAt;

  protected ProfileEntity() {}

  public ProfileEntity(UUID accountId, String displayNickname, String locale) {
    this.accountId = accountId;
    this.displayNickname = displayNickname;
    this.locale = locale;
  }

  public UUID getAccountId() {
    return accountId;
  }

  public String getDisplayNickname() {
    return displayNickname;
  }

  public String getLocale() {
    return locale;
  }

  public Instant getDeletedAt() {
    return deletedAt;
  }

  public void update(String displayNickname, String locale) {
    if (displayNickname != null) {
      this.displayNickname = displayNickname;
    }
    if (locale != null) {
      this.locale = locale;
    }
  }

  public void delete(Instant at) {
    deletedAt = at;
    displayNickname = "Utente eliminato";
    locale = "it";
  }
}

import uuid

from django.contrib.auth.models import AbstractBaseUser
from django.contrib.auth.models import Group as AuthGroup
from django.db import models
from django.db.models import F
from django.db.models import Q
from django.db.models.functions import Lower

from scim2_django.storage import ComparisonKey


class CodeField(models.TextField):
    """A text field converting the codes it reads, as a field decrypting its values would."""

    def from_db_value(self, value, expression, connection):
        return None if value is None else value.upper()


class ExactTextField(models.TextField):
    """A text field telling the case apart on MariaDB too, whose default collation ignores it."""

    def db_parameters(self, connection):
        parameters = super().db_parameters(connection)
        if connection.vendor == "mysql":
            parameters["collation"] = "utf8mb4_nopad_bin"

        return parameters


def comparison_key(field):
    """Return a unique generated field holding the comparison key of a field."""
    return models.GeneratedField(
        expression=ComparisonKey(field),
        output_field=models.TextField(),
        db_persist=True,
        unique=True,
    )


class LooseTextField(models.Field):
    """A field built on Field, which Django stores as text."""

    def get_internal_type(self):
        return "TextField"


class UserRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    external_id = models.TextField(null=True)
    user_name = models.TextField(unique=True)
    user_name_key = comparison_key("user_name")
    display_name = models.TextField(null=True)
    title = models.TextField(null=True)
    nick_name = models.TextField(null=True)
    user_type = models.TextField(null=True, default="Employee")
    given_name = models.TextField(null=True)
    family_name = models.TextField(null=True)
    active = models.BooleanField(null=True)
    password = models.TextField(null=True)
    employee_number = models.TextField(null=True)
    preferred_language = models.TextField()
    email = models.EmailField(blank=True)
    serial = models.CharField(max_length=32, unique=True, null=True)
    badge_number = models.IntegerField(null=True)
    score = models.FloatField(null=True)
    code = CodeField(null=True)
    manager = models.ForeignKey(
        "self", null=True, on_delete=models.SET_NULL, related_name="reports"
    )
    lower_name = models.GeneratedField(
        expression=Lower("user_name"),
        output_field=models.TextField(),
        db_persist=True,
    )
    created = models.DateTimeField(null=True)
    last_modified = models.DateTimeField(null=True)
    version = models.PositiveIntegerField(default=1)


class UserScim(models.Model):
    """A table beside the users, holding what SCIM adds to them."""

    user = models.OneToOneField(
        UserRecord, on_delete=models.CASCADE, primary_key=True, related_name="scim"
    )
    external_id = models.TextField(null=True)
    division = models.TextField(blank=True)
    level = models.IntegerField(default=0)
    created = models.DateTimeField(null=True)
    last_modified = models.DateTimeField(null=True)


class UserCard(models.Model):
    """A table beside the users that cannot be created without a number."""

    user = models.OneToOneField(
        UserRecord, on_delete=models.CASCADE, related_name="card"
    )
    number = models.IntegerField()
    note = models.TextField(null=True)
    issued = models.DateTimeField(null=True)


class UserBadge(models.Model):
    """A table beside the users, queried by another name than its accessor."""

    user = models.OneToOneField(
        UserRecord,
        on_delete=models.CASCADE,
        related_name="badge",
        related_query_name="badge_record",
    )
    label = models.TextField(null=True)


class EmailRecord(models.Model):
    user = models.ForeignKey(
        UserRecord, on_delete=models.CASCADE, related_name="emails"
    )
    value = models.TextField(null=True)
    type = models.TextField(null=True)
    primary = models.BooleanField(null=True)

    class Meta:
        ordering = ["id"]


class DescendingManager(models.Manager):
    """A manager listing the records by descending value."""

    def get_queryset(self):
        return super().get_queryset().order_by("-value")


class PhoneRecord(models.Model):
    """Entries ordered by their manager, not by their model."""

    user = models.ForeignKey(
        UserRecord, on_delete=models.CASCADE, related_name="phones"
    )
    value = models.TextField()

    objects = DescendingManager()


class CertificateRecord(models.Model):
    user = models.ForeignKey(
        UserRecord, on_delete=models.CASCADE, related_name="certificates"
    )
    value = models.BinaryField()
    display = models.TextField(null=True)
    primary = models.BooleanField(default=False)


class GroupRecord(models.Model):
    external_id = models.TextField(null=True)
    display_name = models.TextField(null=True)
    members = models.ManyToManyField(UserRecord, related_name="groups")
    subgroups = models.ManyToManyField(
        "self", symmetrical=False, related_name="parents"
    )
    created = models.DateTimeField(null=True)
    last_modified = models.DateTimeField(null=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["display_name"]


class BadgeRecord(models.Model):
    """A record outside SCIM, whose user cannot be deleted while it exists."""

    user = models.ForeignKey(UserRecord, on_delete=models.PROTECT)


class AliasRecord(models.Model):
    """A record outside SCIM, whose email cannot be deleted while it exists."""

    email = models.ForeignKey(EmailRecord, on_delete=models.PROTECT)


class PassRecord(models.Model):
    """A record outside SCIM, whose user cannot be deleted while it exists, unless along with it."""

    user = models.ForeignKey(UserRecord, on_delete=models.RESTRICT)


class LogRecord(models.Model):
    """A record outside SCIM, whose foreign key to its user only the database enforces."""

    user = models.ForeignKey(UserRecord, on_delete=models.DO_NOTHING)


class Person(models.Model):
    """A model for the mappings the checks refuse."""

    id = models.CharField(primary_key=True, max_length=64, default=uuid.uuid4)
    user_name = models.TextField()
    user_name_key = comparison_key("user_name")
    serial = models.TextField(unique=True, null=True)
    data = models.JSONField(null=True)
    code = CodeField(null=True)
    status = models.TextField(default="new")
    note = LooseTextField(null=True)
    enabled = models.BooleanField(default=True)
    verified = models.BooleanField(db_default=False)
    touched = models.DateTimeField(auto_now=True)
    label = models.TextField(null=True, choices=[("Mr", "Mister"), ("Ms", "Miss")])
    created = models.DateTimeField()
    last_modified = models.DateTimeField()
    version = models.PositiveIntegerField(default=1)


class Applicant(models.Model):
    """A model whose records cannot be created without a boolean and a mentor."""

    id = models.CharField(primary_key=True, max_length=64, default=uuid.uuid4)
    enabled = models.BooleanField()
    mentor = models.ForeignKey(UserRecord, on_delete=models.CASCADE)
    created = models.DateTimeField()
    last_modified = models.DateTimeField()
    version = models.PositiveIntegerField(default=1)


class Volunteer(models.Model):
    """A user that cannot be created without saying whether it is active."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    user_name = models.TextField(unique=True)
    user_name_key = comparison_key("user_name")
    active = models.BooleanField()
    version = models.PositiveIntegerField(default=1)


class Locker(models.Model):
    """A record holding a code that clients set but never read back."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    code = models.IntegerField()
    double = models.GeneratedField(
        expression=F("code") * 2,
        output_field=models.IntegerField(),
        db_persist=True,
    )


class Counted(models.Model):
    """A record counting its writes in a field without default."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    writes = models.PositiveIntegerField()


class Coded(models.Model):
    """A record whose unique code cannot be the empty string twice."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    code = models.TextField(unique=True)


class Contractor(UserRecord):
    """A user stored in two tables, its own one holding the company."""

    company = models.TextField()


class Ticket(models.Model):
    """A record whose primary key is a number that nothing gives."""

    number = models.IntegerField(primary_key=True)


class Address(models.Model):
    person = models.ForeignKey(
        Person, on_delete=models.CASCADE, related_name="addresses"
    )
    value = models.TextField(null=True)


class Note(models.Model):
    """Entries that outlive their person, which Many cannot replace."""

    person = models.ForeignKey(
        Person, null=True, on_delete=models.SET_NULL, related_name="notes"
    )
    value = models.TextField(null=True)


class TaggedUser(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    user_name = models.TextField(unique=True)
    user_name_key = comparison_key("user_name")
    created = models.DateTimeField()
    last_modified = models.DateTimeField()
    version = models.PositiveIntegerField(default=1)


class Tag(models.Model):
    user = models.ForeignKey(TaggedUser, on_delete=models.CASCADE, related_name="tags")
    value = models.TextField()
    note = models.TextField(null=True)

    class Meta:
        ordering = ["id"]


class Member(AbstractBaseUser):
    """A user model whose user name is its email address, without names, and whose groups are not those of django.contrib.auth."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    email = models.EmailField(unique=True)
    email_key = comparison_key("email")
    groups = models.ManyToManyField(GroupRecord, related_name="+")

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"


class Guest(AbstractBaseUser):
    """A user model whose groups are those of django.contrib.auth, without a relation back."""

    name = models.TextField(unique=True)
    name_key = comparison_key("name")
    groups = models.ManyToManyField("auth.Group", related_name="+")

    USERNAME_FIELD = "name"


class GuestScim(models.Model):
    """What SCIM adds to the guests, without the modification date."""

    scim2_resource_type = "User"

    guest = models.OneToOneField(
        Guest, on_delete=models.CASCADE, primary_key=True, related_name="scim"
    )
    external_id = models.TextField(null=True)


class Twin(AbstractBaseUser):
    """A user model with two models beside it."""

    name = models.TextField(unique=True)
    name_key = comparison_key("name")

    USERNAME_FIELD = "name"


class LeftTwinScim(models.Model):
    scim2_resource_type = "User"

    twin = models.OneToOneField(Twin, on_delete=models.CASCADE, related_name="left")


class RightTwinScim(models.Model):
    scim2_resource_type = "User"

    twin = models.OneToOneField(Twin, on_delete=models.CASCADE, related_name="right")


class Team(AuthGroup):
    """The groups of django.contrib.auth, as the admin of a project may show them."""

    class Meta:
        proxy = True


class MailboxRecord(models.Model):
    """A mailbox of the storage contract, whose owner is in its own fields."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    display_name = models.TextField(null=True)
    owner = models.TextField(null=True)
    owner_key = comparison_key("owner")
    owner_display = models.TextField(null=True)
    created = models.DateTimeField()
    last_modified = models.DateTimeField()
    version = models.PositiveIntegerField(default=1)


class MailboxAddressRecord(models.Model):
    mailbox = models.ForeignKey(
        MailboxRecord, on_delete=models.CASCADE, related_name="addresses"
    )
    value = models.TextField(null=True)
    value_key = comparison_key("value")
    type = models.TextField(null=True)

    class Meta:
        ordering = ["id"]


class MailboxAliasRecord(models.Model):
    mailbox = models.ForeignKey(
        MailboxRecord, on_delete=models.CASCADE, related_name="aliases"
    )
    value = ExactTextField(unique=True)

    class Meta:
        ordering = ["id"]


class ProxyMailboxRecord(MailboxRecord):
    """The mailboxes, as another resource type reads them."""

    class Meta:
        proxy = True


class MailboxListRecord(models.Model):
    """Addresses of a mailbox in a unique column named as the one of the aliases."""

    mailbox = models.ForeignKey(
        MailboxRecord, on_delete=models.CASCADE, related_name="lists"
    )
    value = ExactTextField(unique=True)
    value_key = comparison_key("value")

    class Meta:
        ordering = ["id"]


class Keyed(models.Model):
    """A record whose fields are held, or not, by each kind of unique constraint."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    user_name = models.TextField(null=True)
    user_name_key = models.GeneratedField(
        expression=ComparisonKey("user_name"),
        output_field=models.TextField(),
        db_persist=True,
    )
    code = models.TextField(unique=True, null=True)
    together = models.TextField(null=True)
    constrained = models.TextField(null=True)
    conditional = models.TextField(null=True)
    loose = models.TextField(null=True)
    keyed = models.TextField(null=True)
    keyed_key = comparison_key("keyed")

    class Meta:
        unique_together = [("together",)]
        constraints = [
            models.UniqueConstraint(fields=["constrained"], name="keyed_constrained"),
            models.UniqueConstraint(
                fields=["conditional"],
                condition=Q(conditional__isnull=False),
                name="keyed_conditional",
            ),
        ]


class Deferred(models.Model):
    """A user whose external identifier is unique when the transaction commits, on PostgreSQL."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    user_name = models.TextField()
    user_name_key = comparison_key("user_name")
    external_id = models.TextField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["external_id"],
                name="deferred_external_id",
                deferrable=models.Deferrable.DEFERRED,
            ),
        ]

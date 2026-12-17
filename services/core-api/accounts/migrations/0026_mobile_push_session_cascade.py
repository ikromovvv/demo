from django.db import migrations


def set_delete_action(apps, schema_editor, *, action):
    if schema_editor.connection.vendor != "postgresql":
        return
    subscription = apps.get_model("accounts", "MobilePushSubscription")
    session = apps.get_model("accounts", "LoginSession")
    with schema_editor.connection.cursor() as cursor:
        constraints = schema_editor.connection.introspection.get_constraints(cursor, subscription._meta.db_table)
    constraint_name = next(
        name for name, constraint in constraints.items()
        if constraint["foreign_key"] == (session._meta.db_table, "id") and constraint["columns"] == ["session_id"]
    )
    table = schema_editor.quote_name(subscription._meta.db_table)
    constraint = schema_editor.quote_name(constraint_name)
    session_table = schema_editor.quote_name(session._meta.db_table)
    schema_editor.execute(
        f"ALTER TABLE {table} DROP CONSTRAINT {constraint}, "
        f"ADD CONSTRAINT {constraint} FOREIGN KEY (session_id) REFERENCES {session_table} (id) "
        f"ON DELETE {action} DEFERRABLE INITIALLY DEFERRED"
    )


def cascade(apps, schema_editor):
    # A registration can finish after Django's delete collector reads the session children.
    set_delete_action(apps, schema_editor, action="CASCADE")


def restore(apps, schema_editor):
    set_delete_action(apps, schema_editor, action="NO ACTION")


class Migration(migrations.Migration):
    dependencies = [("accounts", "0025_mobile_push")]
    operations = [migrations.RunPython(cascade, restore)]

-- Every update keeps updated_at current and created_at unchanged, whoever
-- makes it: the API, a script, or someone in a SQL client. A soft delete is
-- an update too, so it moves updated_at as well. The later pipelines pick up
-- changed rows by updated_at, so it has to be right for every write.

CREATE FUNCTION set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := extract(epoch FROM now())::bigint;
    NEW.created_at := OLD.created_at;
    RETURN NEW;
END $$;

CREATE TRIGGER roles_set_updated_at
    BEFORE UPDATE ON roles FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER quality_grades_set_updated_at
    BEFORE UPDATE ON quality_grades FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER sensor_types_set_updated_at
    BEFORE UPDATE ON sensor_types FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER infrastructure_types_set_updated_at
    BEFORE UPDATE ON infrastructure_types FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER growing_system_types_set_updated_at
    BEFORE UPDATE ON growing_system_types FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER crop_categories_set_updated_at
    BEFORE UPDATE ON crop_categories FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER cities_set_updated_at
    BEFORE UPDATE ON cities FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER farms_set_updated_at
    BEFORE UPDATE ON farms FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER crops_set_updated_at
    BEFORE UPDATE ON crops FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER sensors_set_updated_at
    BEFORE UPDATE ON sensors FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER harvests_set_updated_at
    BEFORE UPDATE ON harvests FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER users_set_updated_at
    BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER user_permissions_set_updated_at
    BEFORE UPDATE ON user_permissions FOR EACH ROW EXECUTE FUNCTION set_updated_at();

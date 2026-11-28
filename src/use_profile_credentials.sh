# Load the S3 credentials of the Onyxia "Paramètres du profil" script into the AWS_* variables.
# Why: the variables set when the service started expire and override ~/.aws/credentials, which
# the profile script refreshes. Nothing is printed. Use it with:  source src/use_profile_credentials.sh
eval "$(python3 - <<'PY'
import configparser, os
c = configparser.ConfigParser()
c.read(os.path.expanduser("~/.aws/credentials"))
s = os.environ.get("AWS_PROFILE", "default")
s = s if s in c else c.sections()[0]
for key, var in {"aws_access_key_id": "AWS_ACCESS_KEY_ID", "aws_secret_access_key": "AWS_SECRET_ACCESS_KEY",
                 "aws_session_token": "AWS_SESSION_TOKEN"}.items():
    print(f"export {var}='{c.get(s, key)}'" if c.has_option(s, key) else f"unset {var}")
PY
)"
echo "S3 credentials loaded from ~/.aws/credentials (values not shown)"

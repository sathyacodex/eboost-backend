#!/bin/bash
# In compose.yml, only the services WITHOUT a "command" will run this script i.e realm-backend
echo "Running migrations.."
# Run database migrations
python eboost/manage.py  migrate_schemas

#Create a file when migrations are completed
touch /app/migrations_complete

echo "Migrations completed.."
# Run collectstatic
python eboost/manage.py collectstatic --noinput

# Start the gunicorn server
echo "Starting Gunicorn server.."
exec gunicorn eboost.wsgi --chdir eboost --bind 0.0.0.0:8000 --workers 1 --threads 2
#Use a minimal Python image

FROM python:3.10-slim

#Set the working directory

WORKDIR /app

#Copy the application files

COPY index.html app.py ./

#Install required packages (Flask, requests, and gunicorn for production server)

RUN pip install Flask requests gunicorn

#Expose the port the application runs on

EXPOSE 8080

#Command to run the application using gunicorn for performance

CMD ["gunicorn", "--bind", "0.0.0.0:8080", "app:app"]
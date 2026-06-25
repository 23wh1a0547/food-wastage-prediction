import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def send_email(receiver_email, location, accept_link, reject_link):

    sender = "foodwastealertsystem@gmail.com"
    password = "psyh rnhm vwwq dklh"

    maps_link = f"https://www.google.com/maps?q={location}"

    subject = "Food Waste Alert"

    html_body = f"""
    <html>
      <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #22313f;">
        <h2 style="color: #1f3c58;">Surplus food is available</h2>
        <p><strong>Location:</strong> {location}</p>
        <p><a href="{maps_link}" style="color: #2980b9;">View on Google Maps</a></p>
        <p>Please choose your response:</p>
        <div style="margin: 24px 0;">
          <a href="{accept_link}" style="display: inline-block; padding: 12px 22px; margin-right: 12px; background: #27ae60; color: #ffffff; text-decoration: none; border-radius: 8px; font-weight: bold;">Accept</a>
          <a href="{reject_link}" style="display: inline-block; padding: 12px 22px; background: #e74c3c; color: #ffffff; text-decoration: none; border-radius: 8px; font-weight: bold;">Reject</a>
        </div>
      </body>
    </html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = receiver_email
    msg.attach(MIMEText(html_body, "html"))

    try:
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(sender, password)

        server.sendmail(sender, receiver_email, msg.as_string())
        server.quit()

        return "Email sent successfully"

    except Exception as e:
        return str(e)

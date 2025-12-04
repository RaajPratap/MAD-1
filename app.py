from flask import (
    Flask,
    render_template,
    request,
    flash,
    session,
    redirect,
    url_for,
    request,
)
from database import init_db, close_db, default_admin, get_db
import os
from config import get_active_configuration
from flask_bcrypt import Bcrypt
from sessions import login_required
from datetime import date, timedelta

app = Flask(__name__)

# Load configuration based on environment
env = os.environ.get("FLASK_ENV", "development")
config = get_active_configuration(env)
app.config.from_object(config)

# for password hashing and matching
bcrypt = Bcrypt(app)

# initialize the database and ensure default admin user exists
with app.app_context():
    init_db()
    # ensure default admin exists
    raw_password = os.environ.get("DEFAULT_ADMIN_PASSWORD", "admin123")
    admin_hash = bcrypt.generate_password_hash(raw_password).decode("utf-8")
    default_admin(admin_hash)
    print("Database initialized and default admin ensured.")

# Register teardown handler to close database connections
app.teardown_appcontext(close_db)


@app.route("/")
@app.route("/home")
def home():
    return render_template("home.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        role = request.form.get("role")

        if not email or not password or not role:
            flash("All fields are required.")
            return render_template("login.html")

        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "SELECT * FROM users WHERE email = ? AND role = ?",
            (email, role),
        )
        user = cursor.fetchone()

        if not user:
            flash("Invalid email or role.")
            return render_template("login.html")

        if user["status"] == "blocked":
            flash("Your account is blocked. Contact admin.")
            return render_template("login.html")

        stored_hash = user["password_hash"]

        if not bcrypt.check_password_hash(stored_hash, password):
            flash("Invalid password.")
            return render_template("login.html")

        # login success
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        session["name"] = user["name"]

        if user["role"] == "admin":
            return redirect(url_for("admin_dashboard"))
        elif user["role"] == "doctor":
            return redirect(url_for("doctor_dashboard"))
        else:
            return redirect(url_for("patient_dashboard"))

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        # Get form fields
        name = request.form.get("name")
        email = request.form.get("email")
        password = request.form.get("password")
        phone = request.form.get("phone")
        role = request.form.get(
            "role", "patient"
        )  # Default to patient if not specified
        specialization = request.form.get("specialization")

        # Validate inputs
        if not name or not email or not password:
            flash("Name, email, and password are required.")
            return render_template("register.html")

        # Validate doctor-specific fields
        if role == "doctor" and not specialization:
            flash("Specialization is required for doctors.")
            return render_template("register.html")

        db = get_db()
        cursor = db.cursor()

        cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
        existing = cursor.fetchone()
        if existing:
            flash("Email already registered.")
            return render_template("register.html")

        password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

        # Insert into users table with the actual role from the form
        cursor.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            (name, email, password_hash, role),
        )
        user_id = cursor.lastrowid

        # Create role-specific record
        if role == "patient":
            cursor.execute(
                """
                INSERT INTO patients (user_id, phone, address)
                VALUES (?, ?, ?)
                """,
                (user_id, phone, None),
            )
        elif role == "doctor":
            cursor.execute(
                """
                INSERT INTO doctors (user_id, specialization, availability_info)
                VALUES (?, ?, ?)
                """,
                (user_id, specialization, None),
            )

        db.commit()
        flash("Registration successful. Please login.")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/admin/dashboard", methods=["GET"])
@login_required(role="admin")
def admin_dashboard():
    # it will read from the url
    role = request.args.get("role", "all")
    search = request.args.get("search_query", "").strip()
    search_type = request.args.get("search_type", "all")  # all, doctor, patient

    db = get_db()
    cursor = db.cursor()

    # If searching for doctors specifically
    if search_type == "doctor" and search:
        # Search doctors by name or specialization
        query = """
        SELECT u.id, u.name, u.email, u.role, u.status
        FROM users u
        JOIN doctors d ON u.id = d.user_id
        WHERE u.role = 'doctor' 
        AND (u.name LIKE ? OR u.email LIKE ? OR d.specialization LIKE ?)
        """
        search_param = f"%{search}%"
        cursor.execute(query, (search_param, search_param, search_param))
        users = cursor.fetchall()

    # If searching for patients specifically
    elif search_type == "patient" and search:
        # Search patients by name, ID, email, or phone
        query = """
        SELECT u.id, u.name, u.email, u.role, u.status
        FROM users u
        LEFT JOIN patients p ON u.id = p.user_id
        WHERE u.role = 'patient'
        AND (u.name LIKE ? OR u.email LIKE ? OR CAST(u.id AS TEXT) LIKE ? OR p.phone LIKE ?)
        """
        search_param = f"%{search}%"
        cursor.execute(query, (search_param, search_param, search_param, search_param))
        users = cursor.fetchall()

    # Default search (all users)
    else:
        query = "SELECT id, name, email, role, status FROM users"
        params, clauses = [], []

        if not (role == "all"):
            clauses.append("role = ?")
            params.append(role)

        if search:
            clauses.append("(name LIKE ? OR email LIKE ?)")
            search_param = f"%{search}%"
            params.extend([search_param, search_param])

        if clauses:
            query += " WHERE " + " AND ".join(clauses)

        cursor.execute(query, params)
        users = cursor.fetchall()

    # upcoming appointments
    cursor.execute(
        """
    SELECT a.id,
           a.date,
           a.time,
           a.status,
           pu.name AS patient_name,
           du.name AS doctor_name
    FROM appointments a
    JOIN patients p ON a.patient_id = p.id
    JOIN users   pu ON p.user_id = pu.id
    JOIN doctors d ON a.doctor_id = d.id
    JOIN users   du ON d.user_id = du.id
    WHERE a.status = 'scheduled'
    ORDER BY a.date, a.time
    LIMIT 10
    """,
    )

    upcoming_appointments = cursor.fetchall()

    return render_template(
        "admin_dashboard.html",
        users=users,
        selected_role=role,
        search=search,
        search_type=search_type,
        upcoming_appointments=upcoming_appointments,
    )


@app.route("/doctor/dashboard")
@login_required(role="doctor")
def doctor_dashboard():
    db = get_db()
    cursor = db.cursor()

    # get doctor_id
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM doctors WHERE user_id = ?", (user_id,))
    doctor = cursor.fetchone()
    if not doctor:
        flash("Doctor profile not found.")
        return redirect(url_for("logout"))
    doctor_id = doctor["id"]

    # Get filter parameter (default to 'week')
    view_filter = request.args.get("filter", "week")

    today = date.today()

    # Set date range based on filter
    if view_filter == "today":
        start_date = today
        end_date = today
        filter_label = "Today's"
    else:  # week
        start_date = today
        end_date = today + timedelta(days=7)
        filter_label = "This Week's"

    cursor.execute(
        """
        SELECT a.id, a.date, a.time, a.status,
               pu.name AS patient_name, p.phone
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users   pu ON p.user_id = pu.id
        WHERE a.doctor_id = ?
          AND a.date BETWEEN ? AND ?
        ORDER BY a.date, a.time
        """,
        (doctor_id, start_date.isoformat(), end_date.isoformat()),
    )
    appointments = cursor.fetchall()

    cursor.execute(
        """
        SELECT DISTINCT p.id AS patient_id, pu.name AS patient_name, 
               pu.email AS patient_email, p.phone
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users   pu ON p.user_id = pu.id
        WHERE a.doctor_id = ?
        ORDER BY pu.name
        """,
        (doctor_id,),
    )
    patients = cursor.fetchall()

    return render_template(
        "doctor_dashboard.html",
        appointments=appointments,
        patients=patients,
        view_filter=view_filter,
        filter_label=filter_label,
    )


@app.route("/doctor/appointment/<int:appointment_id>", methods=["GET", "POST"])
@login_required(role="doctor")
def doctor_appointment_details(appointment_id):
    """View details and treatment notes for a specific appointment"""
    db = get_db()
    cursor = db.cursor()

    # Verify doctor has access to this appointment
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM doctors WHERE user_id = ?", (user_id,))
    doctor = cursor.fetchone()

    if not doctor:
        flash("Doctor profile not found.")
        return redirect(url_for("logout"))

    doctor_id = doctor["id"]

    # Get appointment details
    cursor.execute(
        """
        SELECT a.id, a.date, a.time, a.status,
               pu.name AS patient_name, pu.email AS patient_email
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN users pu ON p.user_id = pu.id
        WHERE a.id = ? AND a.doctor_id = ?
        """,
        (appointment_id, doctor_id),
    )
    appt = cursor.fetchone()

    if not appt:
        flash("Appointment not found or access denied.")
        return redirect(url_for("doctor_dashboard"))

    # Handle POST request to save treatment notes
    if request.method == "POST":
        diagnosis = request.form.get("diagnosis", "").strip()
        treatment = request.form.get("treatment", "").strip()
        prescription = request.form.get("prescription", "").strip()
        notes = request.form.get("notes", "").strip()

        try:
            # Check if treatment note already exists
            cursor.execute(
                "SELECT id FROM treatment_notes WHERE appointment_id = ?",
                (appointment_id,),
            )
            existing_note = cursor.fetchone()

            if existing_note:
                # Update existing note
                cursor.execute(
                    """
                    UPDATE treatment_notes 
                    SET diagnosis = ?, treatment = ?, prescription = ?, notes = ?
                    WHERE appointment_id = ?
                    """,
                    (diagnosis, treatment, prescription, notes, appointment_id),
                )
                flash("Treatment notes updated successfully!")
            else:
                # Insert new note
                cursor.execute(
                    """
                    INSERT INTO treatment_notes 
                    (appointment_id, diagnosis, treatment, prescription, notes)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (appointment_id, diagnosis, treatment, prescription, notes),
                )
                flash("Treatment notes saved successfully!")

            db.commit()
        except Exception as e:
            db.rollback()
            flash(f"Error saving treatment notes: {str(e)}")

    # Fetch treatment notes if they exist
    cursor.execute(
        """
        SELECT diagnosis, treatment, prescription, notes, created_at
        FROM treatment_notes
        WHERE appointment_id = ?
        """,
        (appointment_id,),
    )
    note = cursor.fetchone()

    return render_template(
        "doctor_appointment_details.html",
        appt=appt,
        note=note,
    )


@app.route("/doctor/appointment/create", methods=["GET", "POST"])
@login_required(role="doctor")
def doctor_create_appointment():
    """Create a new appointment"""
    db = get_db()
    cursor = db.cursor()

    # Get doctor_id
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM doctors WHERE user_id = ?", (user_id,))
    doctor = cursor.fetchone()

    if not doctor:
        flash("Doctor profile not found.")
        return redirect(url_for("logout"))

    doctor_id = doctor["id"]

    if request.method == "POST":
        # Get form data
        patient_id = request.form.get("patient_id")
        appointment_date = request.form.get("date")
        appointment_time = request.form.get("time")
        status = request.form.get("status", "scheduled")

        # Validate inputs
        if not patient_id or not appointment_date or not appointment_time:
            flash("Patient, date, and time are required.")
            return redirect(url_for("doctor_create_appointment"))

        # Check for duplicate appointment (same doctor, date, time)
        cursor.execute(
            """
            SELECT id FROM appointments 
            WHERE doctor_id = ? AND date = ? AND time = ? AND status != 'cancelled'
            """,
            (doctor_id, appointment_date, appointment_time),
        )
        existing_appointment = cursor.fetchone()

        if existing_appointment:
            flash("This time slot is already booked. Please choose a different time.")
            return redirect(url_for("doctor_create_appointment"))

        try:
            # Insert appointment
            cursor.execute(
                """
                INSERT INTO appointments (patient_id, doctor_id, date, time, status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (patient_id, doctor_id, appointment_date, appointment_time, status),
            )
            db.commit()
            flash("Appointment created successfully!")
            return redirect(url_for("doctor_dashboard"))
        except Exception as e:
            db.rollback()
            flash(f"Error creating appointment: {str(e)}")
            return redirect(url_for("doctor_create_appointment"))

    # GET request - fetch all patients for the dropdown
    cursor.execute(
        """
        SELECT p.id, u.name, u.email
        FROM patients p
        JOIN users u ON p.user_id = u.id
        ORDER BY u.name
        """
    )
    all_patients = cursor.fetchall()

    # Get today's date for minimum date validation
    today = date.today().isoformat()

    return render_template(
        "doctor_create_appointment.html",
        patients=all_patients,
        today=today,
    )


@app.route("/doctor/appointment/<int:appointment_id>/update-status", methods=["POST"])
@login_required(role="doctor")
def doctor_update_appointment_status(appointment_id):
    """Update appointment status to completed or cancelled"""
    db = get_db()
    cursor = db.cursor()

    # Verify doctor has access to this appointment
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM doctors WHERE user_id = ?", (user_id,))
    doctor = cursor.fetchone()

    if not doctor:
        flash("Doctor profile not found.")
        return redirect(url_for("logout"))

    doctor_id = doctor["id"]

    # Verify appointment belongs to this doctor
    cursor.execute(
        "SELECT id FROM appointments WHERE id = ? AND doctor_id = ?",
        (appointment_id, doctor_id),
    )
    appt = cursor.fetchone()

    if not appt:
        flash("Appointment not found or access denied.")
        return redirect(url_for("doctor_dashboard"))

    # Get new status from form
    new_status = request.form.get("status")

    if new_status not in ["completed", "cancelled", "scheduled"]:
        flash("Invalid status.")
        return redirect(
            url_for("doctor_appointment_details", appointment_id=appointment_id)
        )

    try:
        cursor.execute(
            "UPDATE appointments SET status = ? WHERE id = ?",
            (new_status, appointment_id),
        )
        db.commit()
        flash(f"Appointment marked as {new_status}!")
    except Exception as e:
        db.rollback()
        flash(f"Error updating appointment: {str(e)}")

    return redirect(
        url_for("doctor_appointment_details", appointment_id=appointment_id)
    )


@app.route("/doctor/availability", methods=["GET", "POST"])
@login_required(role="doctor")
def doctor_availability():
    """Manage doctor availability for next 7 days"""
    db = get_db()
    cursor = db.cursor()

    # Get doctor_id
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM doctors WHERE user_id = ?", (user_id,))
    doctor = cursor.fetchone()

    if not doctor:
        flash("Doctor profile not found.")
        return redirect(url_for("logout"))

    doctor_id = doctor["id"]

    if request.method == "POST":
        # Process availability updates
        today = date.today()

        for i in range(7):
            current_date = today + timedelta(days=i)
            date_str = current_date.isoformat()

            # Check if this day was marked as available
            is_available = request.form.get(f"available_{i}") == "on"
            start_time = request.form.get(f"start_time_{i}", "09:00")
            end_time = request.form.get(f"end_time_{i}", "17:00")

            try:
                # Check if availability record exists
                cursor.execute(
                    "SELECT id FROM doctor_availability WHERE doctor_id = ? AND date = ?",
                    (doctor_id, date_str),
                )
                existing = cursor.fetchone()

                if existing:
                    # Update existing record
                    cursor.execute(
                        """
                        UPDATE doctor_availability 
                        SET is_available = ?, start_time = ?, end_time = ?
                        WHERE doctor_id = ? AND date = ?
                        """,
                        (
                            1 if is_available else 0,
                            start_time,
                            end_time,
                            doctor_id,
                            date_str,
                        ),
                    )
                else:
                    # Insert new record
                    cursor.execute(
                        """
                        INSERT INTO doctor_availability 
                        (doctor_id, date, start_time, end_time, is_available)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            doctor_id,
                            date_str,
                            start_time,
                            end_time,
                            1 if is_available else 0,
                        ),
                    )
            except Exception as e:
                db.rollback()
                flash(f"Error updating availability: {str(e)}")
                return redirect(url_for("doctor_availability"))

        db.commit()
        flash("Availability updated successfully!")
        return redirect(url_for("doctor_dashboard"))

    # GET request - fetch current availability
    today = date.today()
    availability_data = []

    for i in range(7):
        current_date = today + timedelta(days=i)
        date_str = current_date.isoformat()

        cursor.execute(
            """
            SELECT is_available, start_time, end_time 
            FROM doctor_availability 
            WHERE doctor_id = ? AND date = ?
            """,
            (doctor_id, date_str),
        )
        avail = cursor.fetchone()

        availability_data.append(
            {
                "date": current_date,
                "date_str": date_str,
                "day_name": current_date.strftime("%A"),
                "is_available": avail["is_available"] if avail else 1,
                "start_time": avail["start_time"] if avail else "09:00",
                "end_time": avail["end_time"] if avail else "17:00",
            }
        )

    return render_template(
        "doctor_availability.html",
        availability_data=availability_data,
    )


@app.route("/doctor/patient/<int:patient_id>/history")
@login_required(role="doctor")
def doctor_view_patient_history(patient_id):
    """View complete treatment history of a patient"""
    db = get_db()
    cursor = db.cursor()

    # Get doctor_id to verify access
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM doctors WHERE user_id = ?", (user_id,))
    doctor = cursor.fetchone()

    if not doctor:
        flash("Doctor profile not found.")
        return redirect(url_for("logout"))

    doctor_id = doctor["id"]

    # Verify this patient has had appointments with this doctor
    cursor.execute(
        """
        SELECT COUNT(*) as count
        FROM appointments
        WHERE patient_id = ? AND doctor_id = ?
        """,
        (patient_id, doctor_id),
    )
    result = cursor.fetchone()

    if not result or result["count"] == 0:
        flash("You don't have any appointments with this patient.")
        return redirect(url_for("doctor_dashboard"))

    # Get patient information
    cursor.execute(
        """
        SELECT u.name, u.email, p.phone, p.address
        FROM patients p
        JOIN users u ON p.user_id = u.id
        WHERE p.id = ?
        """,
        (patient_id,),
    )
    patient = cursor.fetchone()

    # Get all appointments for this patient (from all doctors)
    cursor.execute(
        """
        SELECT a.id, a.date, a.time, a.status,
               d.specialization,
               u.name AS doctor_name,
               tn.diagnosis, tn.treatment, tn.prescription, tn.notes, tn.created_at
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        JOIN users u ON d.user_id = u.id
        LEFT JOIN treatment_notes tn ON a.id = tn.appointment_id
        WHERE a.patient_id = ?
        ORDER BY a.date DESC, a.time DESC
        """,
        (patient_id,),
    )
    all_appointments = cursor.fetchall()

    # Get appointments with this specific doctor
    cursor.execute(
        """
        SELECT a.id, a.date, a.time, a.status,
               tn.diagnosis, tn.treatment, tn.prescription, tn.notes, tn.created_at
        FROM appointments a
        LEFT JOIN treatment_notes tn ON a.id = tn.appointment_id
        WHERE a.patient_id = ? AND a.doctor_id = ?
        ORDER BY a.date DESC, a.time DESC
        """,
        (patient_id, doctor_id),
    )
    my_appointments = cursor.fetchall()

    return render_template(
        "doctor_patient_history.html",
        patient=patient,
        patient_id=patient_id,
        all_appointments=all_appointments,
        my_appointments=my_appointments,
    )


@app.route("/patient/dashboard")
@login_required(role="patient")
def patient_dashboard():
    """Patient dashboard with appointments, doctors, and specializations"""
    db = get_db()
    cursor = db.cursor()

    # Get patient_id
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM patients WHERE user_id = ?", (user_id,))
    patient = cursor.fetchone()

    if not patient:
        flash("Patient profile not found.")
        return redirect(url_for("logout"))

    patient_id = patient["id"]
    today = date.today()
    week_end = today + timedelta(days=7)

    # Get search parameters
    search_query = request.args.get("search", "").strip()
    search_specialization = request.args.get("specialization", "").strip()

    # Get all specializations
    cursor.execute(
        "SELECT DISTINCT specialization FROM doctors ORDER BY specialization"
    )
    specializations = cursor.fetchall()

    # Get doctors based on search criteria
    if search_query or search_specialization:
        query = """
        SELECT d.id, d.specialization, d.bio, u.name, u.email
        FROM doctors d
        JOIN users u ON d.user_id = u.id
        WHERE u.status = 'active'
        """
        params = []

        if search_specialization:
            query += " AND d.specialization = ?"
            params.append(search_specialization)

        if search_query:
            query += " AND (u.name LIKE ? OR d.specialization LIKE ?)"
            search_param = f"%{search_query}%"
            params.extend([search_param, search_param])

        query += " ORDER BY d.specialization, u.name"
        cursor.execute(query, params)
    else:
        # Get all doctors if no search
        cursor.execute(
            """
            SELECT d.id, d.specialization, d.bio, u.name, u.email
            FROM doctors d
            JOIN users u ON d.user_id = u.id
            WHERE u.status = 'active'
            ORDER BY d.specialization, u.name
            """
        )

    doctors = cursor.fetchall()

    # Get upcoming appointments (today and future)
    cursor.execute(
        """
        SELECT a.id, a.date, a.time, a.status,
               du.name AS doctor_name, d.specialization
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        JOIN users du ON d.user_id = du.id
        WHERE a.patient_id = ? AND a.date >= ?
        ORDER BY a.date, a.time
        """,
        (patient_id, today.isoformat()),
    )
    upcoming_appointments = cursor.fetchall()

    # Get past appointments with treatment notes
    cursor.execute(
        """
        SELECT a.id, a.date, a.time, a.status,
               du.name AS doctor_name, d.specialization,
               tn.diagnosis, tn.prescription, tn.treatment
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        JOIN users du ON d.user_id = du.id
        LEFT JOIN treatment_notes tn ON a.id = tn.appointment_id
        WHERE a.patient_id = ? AND a.date < ?
        ORDER BY a.date DESC, a.time DESC
        LIMIT 10
        """,
        (patient_id, today.isoformat()),
    )
    past_appointments = cursor.fetchall()

    return render_template(
        "patient_dashboard.html",
        specializations=specializations,
        doctors=doctors,
        upcoming_appointments=upcoming_appointments,
        past_appointments=past_appointments,
        today=today.isoformat(),
        week_end=week_end.isoformat(),
        search_query=search_query,
        search_specialization=search_specialization,
    )


@app.route("/patient/book-appointment/<int:doctor_id>", methods=["GET", "POST"])
@login_required(role="patient")
def book_appointment(doctor_id):
    """Book an appointment with a doctor"""
    db = get_db()
    cursor = db.cursor()

    # Get patient_id
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM patients WHERE user_id = ?", (user_id,))
    patient = cursor.fetchone()

    if not patient:
        flash("Patient profile not found.")
        return redirect(url_for("logout"))

    patient_id = patient["id"]

    # Get doctor info
    cursor.execute(
        """
        SELECT d.id, d.specialization, u.name
        FROM doctors d
        JOIN users u ON d.user_id = u.id
        WHERE d.id = ?
        """,
        (doctor_id,),
    )
    doctor = cursor.fetchone()

    if not doctor:
        flash("Doctor not found.")
        return redirect(url_for("patient_dashboard"))

    if request.method == "POST":
        appointment_date = request.form.get("date")
        appointment_time = request.form.get("time")

        if not appointment_date or not appointment_time:
            flash("Date and time are required.")
            return redirect(url_for("book_appointment", doctor_id=doctor_id))

        # Check for duplicate appointment (same doctor, date, time)
        cursor.execute(
            """
            SELECT id FROM appointments 
            WHERE doctor_id = ? AND date = ? AND time = ? AND status != 'cancelled'
            """,
            (doctor_id, appointment_date, appointment_time),
        )
        existing_appointment = cursor.fetchone()

        if existing_appointment:
            flash("This time slot is already booked. Please choose a different time.")
            return redirect(url_for("book_appointment", doctor_id=doctor_id))

        try:
            # Insert appointment
            cursor.execute(
                """
                INSERT INTO appointments (patient_id, doctor_id, date, time, status)
                VALUES (?, ?, ?, ?, 'scheduled')
                """,
                (patient_id, doctor_id, appointment_date, appointment_time),
            )
            db.commit()
            flash("Appointment booked successfully!")
            return redirect(url_for("patient_dashboard"))
        except Exception as e:
            db.rollback()
            flash(f"Error booking appointment: {str(e)}")

    today = date.today().isoformat()

    return render_template(
        "book_appointment.html",
        doctor=doctor,
        today=today,
    )


@app.route("/patient/appointment/<int:appointment_id>/cancel", methods=["POST"])
@login_required(role="patient")
def cancel_appointment(appointment_id):
    """Cancel an appointment"""
    db = get_db()
    cursor = db.cursor()

    # Get patient_id
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM patients WHERE user_id = ?", (user_id,))
    patient = cursor.fetchone()

    if not patient:
        flash("Patient profile not found.")
        return redirect(url_for("logout"))

    patient_id = patient["id"]

    # Verify the appointment belongs to this patient
    cursor.execute(
        "SELECT id FROM appointments WHERE id = ? AND patient_id = ?",
        (appointment_id, patient_id),
    )
    appointment = cursor.fetchone()

    if not appointment:
        flash("Appointment not found or access denied.")
        return redirect(url_for("patient_dashboard"))

    try:
        # Update appointment status to cancelled
        cursor.execute(
            "UPDATE appointments SET status = 'cancelled' WHERE id = ?",
            (appointment_id,),
        )
        db.commit()
        flash("Appointment cancelled successfully.")
    except Exception as e:
        db.rollback()
        flash(f"Error cancelling appointment: {str(e)}")

    return redirect(url_for("patient_dashboard"))


@app.route("/patient/doctor/<int:doctor_id>")
@login_required(role="patient")
def view_doctor_profile(doctor_id):
    """View doctor's detailed profile"""
    db = get_db()
    cursor = db.cursor()

    cursor.execute(
        """
        SELECT d.id, d.specialization, d.bio, d.availability_info,
               u.name, u.email
        FROM doctors d
        JOIN users u ON d.user_id = u.id
        WHERE d.id = ?
        """,
        (doctor_id,),
    )
    doctor = cursor.fetchone()

    if not doctor:
        flash("Doctor not found.")
        return redirect(url_for("patient_dashboard"))

    return render_template("doctor_profile.html", doctor=doctor)


@app.route("/patient/treatment-history")
@login_required(role="patient")
def patient_treatment_history():
    """View patient's complete treatment history"""
    db = get_db()
    cursor = db.cursor()

    # Get patient_id
    user_id = session.get("user_id")
    cursor.execute("SELECT id FROM patients WHERE user_id = ?", (user_id,))
    patient = cursor.fetchone()

    if not patient:
        flash("Patient profile not found.")
        return redirect(url_for("logout"))

    patient_id = patient["id"]

    # Get all appointments with treatment notes
    cursor.execute(
        """
        SELECT a.id, a.date, a.time, a.status,
               d.specialization,
               u.name AS doctor_name,
               tn.diagnosis, tn.treatment, tn.prescription, tn.notes, tn.created_at
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        JOIN users u ON d.user_id = u.id
        LEFT JOIN treatment_notes tn ON a.id = tn.appointment_id
        WHERE a.patient_id = ?
        ORDER BY a.date DESC, a.time DESC
        """,
        (patient_id,),
    )
    appointments = cursor.fetchall()

    # Separate into completed and other appointments
    completed_appointments = [
        appt for appt in appointments if appt["status"] == "completed"
    ]
    other_appointments = [
        appt for appt in appointments if appt["status"] != "completed"
    ]

    return render_template(
        "patient_treatment_history.html",
        completed_appointments=completed_appointments,
        other_appointments=other_appointments,
    )


@app.route("/patient/profile/edit", methods=["GET", "POST"])
@login_required(role="patient")
def edit_patient_profile():
    """Edit patient profile"""
    db = get_db()
    cursor = db.cursor()

    user_id = session.get("user_id")

    # Get current user and patient data
    cursor.execute(
        """
        SELECT u.id, u.name, u.email, p.phone, p.address
        FROM users u
        LEFT JOIN patients p ON u.id = p.user_id
        WHERE u.id = ?
        """,
        (user_id,),
    )
    user = cursor.fetchone()

    if not user:
        flash("User not found.")
        return redirect(url_for("logout"))

    if request.method == "POST":
        name = request.form.get("name")
        phone = request.form.get("phone")
        address = request.form.get("address")

        if not name:
            flash("Name is required.")
            return redirect(url_for("edit_patient_profile"))

        try:
            # Update user name
            cursor.execute(
                "UPDATE users SET name = ? WHERE id = ?",
                (name, user_id),
            )

            # Update patient info
            cursor.execute(
                "UPDATE patients SET phone = ?, address = ? WHERE user_id = ?",
                (phone, address, user_id),
            )

            db.commit()
            session["name"] = name  # Update session
            flash("Profile updated successfully!")
            return redirect(url_for("patient_dashboard"))
        except Exception as e:
            db.rollback()
            flash(f"Error updating profile: {str(e)}")

    return render_template("edit_patient_profile.html", user=user)


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for("home"))


@app.route("/admin/edit/<int:user_id>", methods=["GET", "POST"])
@login_required(role="admin")
def edit_user(user_id):
    db = get_db()
    cursor = db.cursor()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        role = request.form.get("role", "").strip()
        status = request.form.get("status", "").strip()

        if not name or not email or not role or not status:
            flash("Name, email, role and status are required.")
            return redirect(url_for("edit_user", user_id=user_id))

        # check email uniqueness (excluding this user)
        cursor.execute(
            "SELECT id FROM users WHERE email = ? AND id != ?",
            (email, user_id),
        )
        if cursor.fetchone():
            flash("Email already in use by another user.")
            return redirect(url_for("edit_user", user_id=user_id))

        # Get old role to detect role changes
        cursor.execute("SELECT role FROM users WHERE id = ?", (user_id,))
        old_role = cursor.fetchone()["role"]

        # update users table
        cursor.execute(
            """
            UPDATE users
            SET name = ?, email = ?, role = ?, status = ?
            WHERE id = ?
            """,
            (name, email, role, status, user_id),
        )

        # Handle role-specific table updates
        if old_role != role:
            # Role changed - delete old role record and create new one
            if old_role == "patient":
                cursor.execute("DELETE FROM patients WHERE user_id = ?", (user_id,))
            elif old_role == "doctor":
                cursor.execute("DELETE FROM doctors WHERE user_id = ?", (user_id,))

            # Create new role record
            if role == "patient":
                cursor.execute(
                    """
                    INSERT INTO patients (user_id, phone, address)
                    VALUES (?, ?, ?)
                    """,
                    (user_id, phone, None),
                )
            elif role == "doctor":
                specialization = request.form.get("specialization", "General")
                cursor.execute(
                    """
                    INSERT INTO doctors (user_id, specialization, availability_info)
                    VALUES (?, ?, ?)
                    """,
                    (user_id, specialization, None),
                )
        else:
            # Role unchanged - just update existing record
            if role == "patient":
                cursor.execute(
                    """
                    UPDATE patients
                    SET phone = ?
                    WHERE user_id = ?
                    """,
                    (phone, user_id),
                )
            elif role == "doctor":
                specialization = request.form.get("specialization", "")
                if specialization:
                    cursor.execute(
                        """
                        UPDATE doctors
                        SET specialization = ?
                        WHERE user_id = ?
                        """,
                        (specialization, user_id),
                    )

        db.commit()
        flash("User updated successfully.")
        return redirect(url_for("admin_dashboard"))

    # GET: load existing data
    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    if not user:
        flash("User not found.")
        return redirect(url_for("admin_dashboard"))

    # fetch role-specific data
    phone = ""
    specialization = ""

    if user["role"] == "patient":
        cursor.execute(
            "SELECT phone FROM patients WHERE user_id = ?",
            (user_id,),
        )
        patient = cursor.fetchone()
        if patient:
            phone = patient["phone"] or ""
    elif user["role"] == "doctor":
        cursor.execute(
            "SELECT specialization FROM doctors WHERE user_id = ?",
            (user_id,),
        )
        doctor = cursor.fetchone()
        if doctor:
            specialization = doctor["specialization"] or ""

    return render_template(
        "edit_user.html",
        user=user,
        phone=phone,
        specialization=specialization,
    )


# delete_user
@app.route("/admin/user/<int:user_id>/delete", methods=["POST"])
@login_required(role="admin")
def delete_user(user_id):
    db = get_db()
    cursor = db.cursor()

    # remove role-specific records if they exist
    cursor.execute("DELETE FROM patients WHERE user_id = ?", (user_id,))
    cursor.execute("DELETE FROM doctors WHERE user_id = ?", (user_id,))

    # remove from users
    cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
    db.commit()

    flash("User deleted.")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/user/<int:user_id>/block", methods=["POST"])
@login_required(role="admin")
def block_user(user_id):
    db = get_db()
    cursor = db.cursor()

    # get current status
    cursor.execute("SELECT status FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        flash("User not found.")
        return redirect(url_for("admin_dashboard"))

    current = row["status"]

    # toggle
    new_status = "blocked" if current == "active" else "active"

    cursor.execute(
        "UPDATE users SET status = ? WHERE id = ?",
        (new_status, user_id),
    )
    db.commit()

    flash(f"User status changed to {new_status}.")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/appointments/create", methods=["GET", "POST"])
@login_required(role="admin")
def create_appointment():
    db = get_db()
    cursor = db.cursor()

    if request.method == "POST":
        patient_id = request.form.get("patient_id", "").strip()
        doctor_id = request.form.get("doctor_id", "").strip()
        date = request.form.get("date", "").strip()
        time = request.form.get("time", "").strip()
        status = request.form.get("status", "").strip() or "scheduled"

        # basic validation
        if not patient_id or not doctor_id or not date or not time:
            flash("All fields are required.")
            return redirect(url_for("create_appointment"))

        # enforce availability
        cursor.execute(
            """
            SELECT start_time, end_time
            FROM doctor_availability
            WHERE doctor_id = ? AND date = ?
            """,
            (doctor_id, date),
        )
        availability = cursor.fetchone()
        if not availability:
            flash("Selected doctor has no availability on this date.")
            return redirect(url_for("create_appointment"))

        start = availability["start_time"]  # 'HH:MM'
        end = availability["end_time"]

        if not (start <= time <= end):
            flash(f"Time must be between {start} and {end} for this doctor.")
            return redirect(url_for("create_appointment"))

        # (optional) prevent double booking: same doctor+date+time
        cursor.execute(
            """
            SELECT 1
            FROM appointments
            WHERE doctor_id = ? AND date = ? AND time = ?
            """,
            (doctor_id, date, time),
        )
        if cursor.fetchone():
            flash("Doctor already has an appointment at this time.")
            return redirect(url_for("create_appointment"))

        # create appointment
        cursor.execute(
            """
            INSERT INTO appointments (patient_id, doctor_id, date, time, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (patient_id, doctor_id, date, time, status),
        )
        db.commit()
        flash("Appointment created successfully.")
        return redirect(url_for("admin_dashboard"))

    # GET: load patients + doctors
    cursor.execute(
        """
        SELECT p.id, u.name
        FROM patients p
        JOIN users u ON p.user_id = u.id
        ORDER BY u.name
        """
    )
    patients = cursor.fetchall()

    cursor.execute(
        """
        SELECT d.id, u.name
        FROM doctors d
        JOIN users u ON d.user_id = u.id
        ORDER BY u.name
        """
    )
    doctors = cursor.fetchall()

    return render_template(
        "create_appointment.html",
        patients=patients,
        doctors=doctors,
    )


if __name__ == "__main__":
    app.run(debug=True)

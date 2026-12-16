
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection
from config import Config
from functools import wraps
from datetime import date

app = Flask(__name__)
app.config.from_object(Config)


# Login Required
def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first!", "error")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


# Home
@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


# Register
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("All fields are required!", "error")
            return redirect(url_for("register"))

        if len(password) < 6:
            flash("Password must contain at least 6 characters!", "error")
            return redirect(url_for("register"))

        connection = get_db_connection()
        if connection is None:
            flash("Database connection failed!", "error")
            return redirect(url_for("register"))

        cursor = connection.cursor()

        try:
            cursor.execute(
                "SELECT id FROM users WHERE email = %s", (email,)
            )

            if cursor.fetchone():
                flash("Email already registered!", "error")
                return redirect(url_for("register"))

            hashed_password = generate_password_hash(password)

            cursor.execute(
                """
                INSERT INTO users (name, email, password)
                VALUES (%s, %s, %s)
                """,
                (name, email, hashed_password)
            )

            connection.commit()
            flash("Registration successful! Please login.", "success")
            return redirect(url_for("login"))

        except Exception as error:
            connection.rollback()
            print("Registration Error:", error)
            flash("Registration failed!", "error")

        finally:
            cursor.close()
            connection.close()

    return render_template("register.html")


# Login
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        connection = get_db_connection()
        if connection is None:
            flash("Database connection failed!", "error")
            return redirect(url_for("login"))

        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute(
                "SELECT * FROM users WHERE email = %s", (email,)
            )
            user = cursor.fetchone()

            if user and check_password_hash(user["password"], password):
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]

                flash("Welcome back!", "success")
                return redirect(url_for("dashboard"))

            flash("Invalid email or password!", "error")

        except Exception as error:
            print("Login Error:", error)
            flash("Unable to login!", "error")

        finally:
            cursor.close()
            connection.close()

    return render_template("login.html")


# Dashboard
@app.route("/dashboard")
@login_required
def dashboard():
    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed!", "error")
        return redirect(url_for("login"))

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN type='Income'
                THEN amount ELSE 0 END), 0) AS total_income,
                COALESCE(SUM(CASE WHEN type='Expense'
                THEN amount ELSE 0 END), 0) AS total_expense
            FROM transactions
            WHERE user_id = %s
            """,
            (session["user_id"],)
        )

        summary = cursor.fetchone()

        summary["total_income"] = float(summary["total_income"])
        summary["total_expense"] = float(summary["total_expense"])

        balance = summary["total_income"] - summary["total_expense"]

        cursor.execute(
            """
            SELECT * FROM transactions
            WHERE user_id = %s
            ORDER BY transaction_date DESC, id DESC
            LIMIT 5
            """,
            (session["user_id"],)
        )

        recent_transactions = cursor.fetchall()

        return render_template(
            "dashboard.html",
            summary=summary,
            balance=balance,
            recent_transactions=recent_transactions
        )

    except Exception as error:
        print("Dashboard Error:", error)
        flash("Unable to load dashboard!", "error")
        return redirect(url_for("login"))

    finally:
        cursor.close()
        connection.close()


# Add Transaction
@app.route("/add-transaction", methods=["GET", "POST"])
@login_required
def add_transaction():
    if request.method == "POST":
        transaction_type = request.form.get("type")
        amount = request.form.get("amount")
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        transaction_date = request.form.get("transaction_date")

        if transaction_type not in ["Income", "Expense"]:
            flash("Invalid transaction type!", "error")
            return redirect(url_for("add_transaction"))

        try:
            amount = float(amount)
            if amount <= 0:
                raise ValueError
        except (ValueError, TypeError):
            flash("Enter a valid amount!", "error")
            return redirect(url_for("add_transaction"))

        if not category or not transaction_date:
            flash("Please fill all required fields!", "error")
            return redirect(url_for("add_transaction"))

        connection = get_db_connection()
        if connection is None:
            flash("Database connection failed!", "error")
            return redirect(url_for("add_transaction"))

        cursor = connection.cursor()

        try:
            cursor.execute(
                """
                INSERT INTO transactions
                (user_id, type, amount, category, description, transaction_date)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    session["user_id"],
                    transaction_type,
                    amount,
                    category,
                    description,
                    transaction_date
                )
            )

            connection.commit()
            flash("Transaction added successfully!", "success")
            return redirect(url_for("dashboard"))

        except Exception as error:
            connection.rollback()
            print("Add Transaction Error:", error)
            flash("Unable to save transaction!", "error")

        finally:
            cursor.close()
            connection.close()

    return render_template("add_transaction.html", today=date.today().isoformat())


# All Transactions
@app.route("/transactions")
@login_required
def transactions():
    search = request.args.get("search", "").strip()
    transaction_type = request.args.get("type", "").strip()

    connection = get_db_connection()
    if connection is None:
        flash("Database connection failed!", "error")
        return redirect(url_for("dashboard"))

    cursor = connection.cursor(dictionary=True)

    try:
        query = """
            SELECT * FROM transactions
            WHERE user_id = %s
        """
        params = [session["user_id"]]

        if search:
            query += " AND (category LIKE %s OR description LIKE %s)"
            params.extend([f"%{search}%", f"%{search}%"])

        if transaction_type in ["Income", "Expense"]:
            query += " AND type = %s"
            params.append(transaction_type)

        query += " ORDER BY transaction_date DESC, id DESC"

        cursor.execute(query, tuple(params))
        all_transactions = cursor.fetchall()

        return render_template(
            "transactions.html",
            transactions=all_transactions,
            search=search,
            selected_type=transaction_type
        )

    except Exception as error:
        print("Transactions Error:", error)
        flash("Unable to load transactions!", "error")
        return redirect(url_for("dashboard"))

    finally:
        cursor.close()
        connection.close()


# Delete Transaction
@app.route("/delete-transaction/<int:transaction_id>", methods=["POST"])
@login_required
def delete_transaction(transaction_id):
    connection = get_db_connection()

    if connection is None:
        flash("Database connection failed!", "error")
        return redirect(url_for("transactions"))

    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            DELETE FROM transactions
            WHERE id = %s AND user_id = %s
            """,
            (transaction_id, session["user_id"])
        )

        connection.commit()

        if cursor.rowcount:
            flash("Transaction deleted successfully!", "success")
        else:
            flash("Transaction not found!", "error")

    except Exception as error:
        connection.rollback()
        print("Delete Error:", error)
        flash("Unable to delete transaction!", "error")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("transactions"))


# Logout
@app.route("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been logged out!", "success")
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)

from flask import Flask, render_template, redirect, url_for, session, request
import mysql.connector
import bcrypt
import os
from werkzeug.utils import secure_filename
from config import MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE


app = Flask(__name__)
app.secret_key = "restaurant_food_ordering_secret_key"

UPLOAD_FOLDER = "static/images"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


def get_db_connection():
    return mysql.connector.connect(
        host=MYSQL_HOST,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DATABASE
    )


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


@app.route("/")
def home():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            foods.id,
            foods.food_name,
            foods.description,
            foods.price,
            foods.image,
            categories.category_name
        FROM foods
        LEFT JOIN categories
        ON foods.category_id = categories.id
        ORDER BY foods.id DESC
    """)

    foods = cursor.fetchall()

    cursor.execute("""
        SELECT
            id,
            category_name
        FROM categories
        ORDER BY category_name
    """)

    categories = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "index.html",
        foods=foods,
        categories=categories
    )


@app.route("/menu")
def menu():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    search = request.args.get("search", "").strip()
    category_id = request.args.get("category", "").strip()

    query = """
        SELECT
            foods.id,
            foods.food_name,
            foods.description,
            foods.price,
            foods.image,
            categories.category_name
        FROM foods
        LEFT JOIN categories
        ON foods.category_id = categories.id
        WHERE 1=1
    """

    values = []

    if search:
        query += """
            AND (
                foods.food_name LIKE %s
                OR foods.description LIKE %s
            )
        """

        values.extend([
            "%" + search + "%",
            "%" + search + "%"
        ])

    if category_id:
        query += " AND foods.category_id = %s"
        values.append(category_id)

    query += " ORDER BY foods.id DESC"

    cursor.execute(query, tuple(values))
    foods = cursor.fetchall()

    cursor.execute("""
        SELECT
            id,
            category_name
        FROM categories
        ORDER BY category_name
    """)

    categories = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "menu.html",
        foods=foods,
        categories=categories,
        search=search,
        selected_category=category_id
    )


@app.route("/add-to-cart/<int:food_id>")
def add_to_cart(food_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        "SELECT id FROM foods WHERE id = %s",
        (food_id,)
    )

    food = cursor.fetchone()

    cursor.close()
    connection.close()

    if not food:
        return "Food not found.", 404

    cart = session.get("cart", {})
    food_id = str(food_id)

    if food_id in cart:
        cart[food_id] += 1
    else:
        cart[food_id] = 1

    session["cart"] = cart
    session.modified = True

    return redirect(url_for("cart"))


@app.route("/cart")
def cart():
    cart_data = session.get("cart", {})

    if not cart_data:
        return render_template(
            "cart.html",
            cart_items=[],
            total=0
        )

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cart_items = []
    total = 0

    for food_id, quantity in cart_data.items():
        cursor.execute(
            """
            SELECT
                id,
                food_name,
                description,
                price,
                image
            FROM foods
            WHERE id = %s
            """,
            (int(food_id),)
        )

        food = cursor.fetchone()

        if food:
            quantity = int(quantity)
            subtotal = float(food["price"]) * quantity

            cart_items.append({
                "id": food["id"],
                "food_name": food["food_name"],
                "description": food["description"],
                "price": food["price"],
                "image": food["image"],
                "quantity": quantity,
                "subtotal": subtotal
            })

            total += subtotal

    cursor.close()
    connection.close()

    return render_template(
        "cart.html",
        cart_items=cart_items,
        total=total
    )


@app.route("/remove-cart/<int:food_id>")
def remove_cart(food_id):
    cart = session.get("cart", {})
    food_id = str(food_id)

    if food_id in cart:
        del cart[food_id]

    session["cart"] = cart
    session.modified = True

    return redirect(url_for("cart"))


@app.route("/update-cart/<int:food_id>", methods=["POST"])
def update_cart(food_id):
    cart = session.get("cart", {})
    quantity = request.form.get("quantity", "1")

    try:
        quantity = int(quantity)
    except ValueError:
        quantity = 1

    food_id = str(food_id)

    if quantity <= 0:
        cart.pop(food_id, None)
    else:
        cart[food_id] = quantity

    session["cart"] = cart
    session.modified = True

    return redirect(url_for("cart"))


@app.route("/add-to-wishlist/<int:food_id>")
def add_to_wishlist(food_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT
            id
        FROM wishlist
        WHERE user_id = %s
        AND food_id = %s
    """, (user_id, food_id))

    existing = cursor.fetchone()

    if not existing:
        cursor.execute("""
            INSERT INTO wishlist
            (
                user_id,
                food_id
            )
            VALUES (%s, %s)
        """, (user_id, food_id))

        connection.commit()

    cursor.close()
    connection.close()

    return redirect(url_for("wishlist"))


@app.route("/wishlist")
def wishlist():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            foods.id,
            foods.food_name,
            foods.description,
            foods.price,
            foods.image,
            categories.category_name
        FROM wishlist
        INNER JOIN foods
        ON wishlist.food_id = foods.id
        LEFT JOIN categories
        ON foods.category_id = categories.id
        WHERE wishlist.user_id = %s
        ORDER BY wishlist.id DESC
    """, (user_id,))

    foods = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "wishlist.html",
        foods=foods
    )


@app.route("/remove-wishlist/<int:food_id>")
def remove_wishlist(food_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("""
        DELETE FROM wishlist
        WHERE user_id = %s
        AND food_id = %s
    """, (user_id, food_id))

    connection.commit()

    cursor.close()
    connection.close()

    return redirect(url_for("wishlist"))


@app.route("/register", methods=["GET", "POST"])
def register():
    error = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        if not name or not email or not phone or not password:
            error = "Please fill all fields."
        else:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                "SELECT id FROM users WHERE email = %s",
                (email,)
            )

            existing = cursor.fetchone()

            if existing:
                error = "Email already registered."
            else:
                hashed_password = bcrypt.hashpw(
                    password.encode("utf-8"),
                    bcrypt.gensalt()
                ).decode("utf-8")

                cursor.execute("""
                    INSERT INTO users
                    (
                        name,
                        email,
                        phone,
                        password
                    )
                    VALUES (%s, %s, %s, %s)
                """, (
                    name,
                    email,
                    phone,
                    hashed_password
                ))

                connection.commit()

                cursor.close()
                connection.close()

                return redirect(url_for("login"))

            cursor.close()
            connection.close()

    return render_template(
        "register.html",
        error=error
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                id,
                name,
                email,
                password
            FROM users
            WHERE email = %s
        """, (email,))

        user = cursor.fetchone()

        cursor.close()
        connection.close()

        if user:
            stored_password = user["password"]

            try:
                valid_password = bcrypt.checkpw(
                    password.encode("utf-8"),
                    stored_password.encode("utf-8")
                )
            except Exception:
                valid_password = password == stored_password

            if valid_password:
                session["user_id"] = user["id"]
                session["user_name"] = user["name"]
                session["user_email"] = user["email"]

                return redirect(url_for("home"))

        error = "Invalid email or password."

    return render_template(
        "login.html",
        error=error
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    if "user_id" not in session:
        return redirect(url_for("login"))

    cart_data = session.get("cart", {})

    if not cart_data:
        return redirect(url_for("cart"))

    user_id = session["user_id"]

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    ids = list(cart_data.keys())
    placeholders = ",".join(["%s"] * len(ids))

    cursor.execute(
        f"""
        SELECT
            id,
            food_name,
            price,
            image
        FROM foods
        WHERE id IN ({placeholders})
        """,
        tuple(ids)
    )

    foods = cursor.fetchall()

    total = 0

    for food in foods:
        quantity = cart_data.get(str(food["id"]), 1)
        total += float(food["price"]) * quantity

    error = None

    if request.method == "POST":
        customer_name = request.form.get(
            "customer_name",
            ""
        ).strip()

        phone = request.form.get(
            "phone",
            ""
        ).strip()

        address = request.form.get(
            "address",
            ""
        ).strip()

        payment_method = request.form.get(
            "payment_method",
            "Cash on Delivery"
        )

        if not customer_name or not phone or not address:
            error = "Please fill all required fields."
        else:
            cursor.execute("""
                INSERT INTO orders
                (
                    user_id,
                    customer_name,
                    phone,
                    address,
                    total_amount,
                    payment_method,
                    order_status,
                    payment_status
                )
                VALUES
                (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    'Pending',
                    'Pending'
                )
            """, (
                user_id,
                customer_name,
                phone,
                address,
                total,
                payment_method
            ))

            order_id = cursor.lastrowid

            for food in foods:
                quantity = cart_data.get(
                    str(food["id"]),
                    1
                )

                cursor.execute("""
                    INSERT INTO order_items
                    (
                        order_id,
                        food_id,
                        quantity,
                        price
                    )
                    VALUES (%s, %s, %s, %s)
                """, (
                    order_id,
                    food["id"],
                    quantity,
                    food["price"]
                ))

            connection.commit()

            session["cart"] = {}
            session.modified = True

            cursor.close()
            connection.close()

            session["last_order_id"] = order_id

            return redirect(
                url_for(
                    "order_success",
                    order_id=order_id
                )
            )

    cursor.close()
    connection.close()

    return render_template(
        "checkout.html",
        foods=foods,
        total=total,
        error=error
    )


@app.route("/order-success/<int:order_id>")
def order_success(order_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM orders
        WHERE id = %s
        AND user_id = %s
    """, (
        order_id,
        session["user_id"]
    ))

    order = cursor.fetchone()

    cursor.close()
    connection.close()

    if not order:
        return "Order not found.", 404

    return render_template(
        "order_success.html",
        order=order
    )


@app.route("/my-orders")
def my_orders():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            id,
            customer_name,
            phone,
            address,
            total_amount,
            payment_method,
            payment_status,
            order_status,
            created_at
        FROM orders
        WHERE user_id = %s
        ORDER BY id DESC
    """, (user_id,))

    orders = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "my_orders.html",
        orders=orders
    )


@app.route("/profile", methods=["GET", "POST"])
def profile():
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    message = None
    error = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()

        if not name or not phone:
            error = "Name and phone are required."
        else:
            cursor.execute("""
                UPDATE users
                SET
                    name = %s,
                    phone = %s
                WHERE id = %s
            """, (
                name,
                phone,
                user_id
            ))

            connection.commit()

            session["user_name"] = name
            message = "Profile updated successfully."

    cursor.execute("""
        SELECT
            id,
            name,
            email,
            phone
        FROM users
        WHERE id = %s
    """, (user_id,))

    user = cursor.fetchone()

    cursor.close()
    connection.close()

    return render_template(
        "profile.html",
        user=user,
        message=message,
        error=error
    )


@app.route("/review/<int:food_id>", methods=["GET", "POST"])
def review(food_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            id,
            food_name,
            description,
            price,
            image
        FROM foods
        WHERE id = %s
    """, (food_id,))

    food = cursor.fetchone()

    if not food:
        cursor.close()
        connection.close()
        return "Food not found.", 404

    message = None
    error = None

    if request.method == "POST":
        rating = request.form.get("rating", "").strip()
        review_text = request.form.get("review", "").strip()

        if not rating or not review_text:
            error = "Please select a rating and write a review."
        else:
            try:
                rating = int(rating)

                if rating < 1 or rating > 5:
                    error = "Rating must be between 1 and 5."
                else:
                    cursor.execute("""
                        INSERT INTO reviews
                        (
                            user_id,
                            food_id,
                            rating,
                            review
                        )
                        VALUES (%s, %s, %s, %s)
                    """, (
                        user_id,
                        food_id,
                        rating,
                        review_text
                    ))

                    connection.commit()

                    message = "Review Submitted Successfully!"

            except ValueError:
                error = "Invalid rating."

    cursor.execute("""
        SELECT
            reviews.id,
            reviews.rating,
            reviews.review,
            reviews.created_at,
            users.name
        FROM reviews
        INNER JOIN users
        ON reviews.user_id = users.id
        WHERE reviews.food_id = %s
        ORDER BY reviews.id DESC
    """, (food_id,))

    reviews = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "review.html",
        food=food,
        reviews=reviews,
        message=message,
        error=error
    )


@app.route("/contact", methods=["GET", "POST"])
def contact():
    message = None
    error = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        user_message = request.form.get("message", "").strip()

        if not name or not email or not user_message:
            error = "Please fill all fields."
        else:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO contact_messages
                (
                    name,
                    email,
                    message
                )
                VALUES (%s, %s, %s)
            """, (
                name,
                email,
                user_message
            ))

            connection.commit()

            cursor.close()
            connection.close()

            message = "Message sent successfully!"

    return render_template(
        "contact.html",
        message=message,
        error=error
    )


@app.route("/admin")
def admin_dashboard():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("SELECT COUNT(*) AS total FROM foods")
    total_foods = cursor.fetchone()["total"]

    cursor.execute("SELECT COUNT(*) AS total FROM orders")
    total_orders = cursor.fetchone()["total"]

    cursor.execute("SELECT COUNT(*) AS total FROM users")
    total_users = cursor.fetchone()["total"]

    cursor.execute("""
        SELECT COALESCE(SUM(total_amount), 0) AS total
        FROM orders
        WHERE order_status != 'Cancelled'
    """)

    total_revenue = cursor.fetchone()["total"]

    cursor.close()
    connection.close()

    return render_template(
        "admin/dashboard.html",
        total_foods=total_foods,
        total_orders=total_orders,
        total_users=total_users,
        total_revenue=total_revenue
    )


@app.route("/admin/add-food", methods=["GET", "POST"])
def add_food():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    message = None
    error = None

    if request.method == "POST":
        food_name = request.form.get("food_name", "").strip()
        description = request.form.get("description", "").strip()
        price = request.form.get("price", "").strip()
        category_id = request.form.get("category_id", "").strip()

        image = request.files.get("image")
        image_name = None

        if image and image.filename:
            if allowed_file(image.filename):
                image_name = secure_filename(image.filename)

                image.save(
                    os.path.join(
                        app.config["UPLOAD_FOLDER"],
                        image_name
                    )
                )
            else:
                error = "Invalid image format."

        if not food_name or not price or not category_id:
            error = "Please fill all required fields."

        if not error:
            cursor.execute("""
                INSERT INTO foods
                (
                    food_name,
                    description,
                    price,
                    image,
                    category_id
                )
                VALUES (%s, %s, %s, %s, %s)
            """, (
                food_name,
                description,
                price,
                image_name,
                category_id
            ))

            connection.commit()

            message = "Food added successfully."

    cursor.execute("""
        SELECT
            id,
            category_name
        FROM categories
        ORDER BY category_name
    """)

    categories = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/add_food.html",
        categories=categories,
        message=message,
        error=error
    )


@app.route("/admin/manage-foods")
def manage_foods():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            foods.id,
            foods.food_name,
            foods.description,
            foods.price,
            foods.image,
            foods.category_id,
            categories.category_name
        FROM foods
        LEFT JOIN categories
        ON foods.category_id = categories.id
        ORDER BY foods.id DESC
    """)

    foods = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/manage_foods.html",
        foods=foods
    )


@app.route("/admin/edit-food/<int:food_id>", methods=["GET", "POST"])
def edit_food(food_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            id,
            food_name,
            description,
            price,
            image,
            category_id
        FROM foods
        WHERE id = %s
    """, (food_id,))

    food = cursor.fetchone()

    if not food:
        cursor.close()
        connection.close()
        return "Food not found.", 404

    message = None
    error = None

    if request.method == "POST":
        food_name = request.form.get("food_name", "").strip()
        description = request.form.get("description", "").strip()
        price = request.form.get("price", "").strip()
        category_id = request.form.get("category_id", "").strip()

        image = request.files.get("image")
        image_name = food["image"]

        if image and image.filename:
            if allowed_file(image.filename):
                image_name = secure_filename(image.filename)

                image.save(
                    os.path.join(
                        app.config["UPLOAD_FOLDER"],
                        image_name
                    )
                )
            else:
                error = "Invalid image format."

        if not food_name or not price or not category_id:
            error = "Please fill all required fields."

        if not error:
            cursor.execute("""
                UPDATE foods
                SET
                    food_name = %s,
                    description = %s,
                    price = %s,
                    image = %s,
                    category_id = %s
                WHERE id = %s
            """, (
                food_name,
                description,
                price,
                image_name,
                category_id,
                food_id
            ))

            connection.commit()

            message = "Food updated successfully."

            cursor.execute("""
                SELECT
                    id,
                    food_name,
                    description,
                    price,
                    image,
                    category_id
                FROM foods
                WHERE id = %s
            """, (food_id,))

            food = cursor.fetchone()

    cursor.execute("""
        SELECT
            id,
            category_name
        FROM categories
        ORDER BY category_name
    """)

    categories = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/edit_food.html",
        food=food,
        categories=categories,
        message=message,
        error=error
    )


@app.route("/admin/delete-food/<int:food_id>")
def delete_food(food_id):
    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute(
        "DELETE FROM foods WHERE id = %s",
        (food_id,)
    )

    connection.commit()

    cursor.close()
    connection.close()

    return redirect(url_for("manage_foods"))


@app.route("/admin/categories")
def manage_categories():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            id,
            category_name
        FROM categories
        ORDER BY id DESC
    """)

    categories = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/manage_categories.html",
        categories=categories
    )


@app.route("/admin/add-category", methods=["GET", "POST"])
def add_category():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    message = None
    error = None

    if request.method == "POST":
        category_name = request.form.get(
            "category_name",
            ""
        ).strip()

        if not category_name:
            error = "Please enter category name."
        else:
            cursor.execute("""
                SELECT
                    id
                FROM categories
                WHERE category_name = %s
            """, (category_name,))

            existing = cursor.fetchone()

            if existing:
                error = "Category already exists."
            else:
                cursor.execute("""
                    INSERT INTO categories
                    (
                        category_name
                    )
                    VALUES (%s)
                """, (category_name,))

                connection.commit()

                message = "Category added successfully."

    cursor.close()
    connection.close()

    return render_template(
        "admin/add_category.html",
        message=message,
        error=error
    )


@app.route(
    "/admin/edit-category/<int:category_id>",
    methods=["GET", "POST"]
)
def edit_category(category_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            id,
            category_name
        FROM categories
        WHERE id = %s
    """, (category_id,))

    category = cursor.fetchone()

    if not category:
        cursor.close()
        connection.close()
        return "Category not found.", 404

    message = None
    error = None

    if request.method == "POST":
        category_name = request.form.get(
            "category_name",
            ""
        ).strip()

        if not category_name:
            error = "Please enter category name."
        else:
            cursor.execute("""
                UPDATE categories
                SET category_name = %s
                WHERE id = %s
            """, (
                category_name,
                category_id
            ))

            connection.commit()

            message = "Category updated successfully."

            cursor.execute("""
                SELECT
                    id,
                    category_name
                FROM categories
                WHERE id = %s
            """, (category_id,))

            category = cursor.fetchone()

    cursor.close()
    connection.close()

    return render_template(
        "admin/edit_category.html",
        category=category,
        message=message,
        error=error
    )


@app.route("/admin/delete-category/<int:category_id>")
def delete_category(category_id):
    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute(
        "DELETE FROM categories WHERE id = %s",
        (category_id,)
    )

    connection.commit()

    cursor.close()
    connection.close()

    return redirect(url_for("manage_categories"))


@app.route("/admin/manage-orders")
def manage_orders():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT
            id,
            user_id,
            customer_name,
            phone,
            address,
            total_amount,
            payment_method,
            payment_status,
            order_status,
            created_at
        FROM orders
        ORDER BY id DESC
    """)

    orders = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/manage_orders.html",
        orders=orders
    )


@app.route("/admin/view-order/<int:order_id>")
def view_order(order_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT *
        FROM orders
        WHERE id = %s
    """, (order_id,))

    order = cursor.fetchone()

    if not order:
        cursor.close()
        connection.close()
        return "Order not found.", 404

    cursor.execute("""
        SELECT
            order_items.id,
            order_items.quantity,
            order_items.price,
            foods.food_name,
            foods.image
        FROM order_items
        INNER JOIN foods
        ON order_items.food_id = foods.id
        WHERE order_items.order_id = %s
    """, (order_id,))

    items = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/view_order.html",
        order=order,
        items=items
    )


@app.route(
    "/admin/update-order/<int:order_id>",
    methods=["GET", "POST"]
)
def update_order(order_id):
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    message = None
    error = None

    if request.method == "POST":
        order_status = request.form.get(
            "order_status",
            ""
        ).strip()

        payment_status = request.form.get(
            "payment_status",
            ""
        ).strip()

        cursor.execute("""
            UPDATE orders
            SET
                order_status = %s,
                payment_status = %s
            WHERE id = %s
        """, (
            order_status,
            payment_status,
            order_id
        ))

        connection.commit()

        message = "Order updated successfully."

    cursor.execute("""
        SELECT *
        FROM orders
        WHERE id = %s
    """, (order_id,))

    order = cursor.fetchone()

    cursor.close()
    connection.close()

    if not order:
        return "Order not found.", 404

    return render_template(
        "admin/update_order.html",
        order=order,
        message=message,
        error=error
    )


@app.route("/admin/view-website")
def view_website():
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(debug=True)
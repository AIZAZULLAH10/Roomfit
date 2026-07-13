# SmartRoomMatch Frontend Details

## Overview
The SmartRoomMatch frontend is built entirely using **Vanilla HTML, CSS, and JavaScript (ES Modules)**. No heavy frameworks like React, Angular, or Vue are used. This decision ensures ultra-fast load times, maximum browser compatibility, and straightforward DOM manipulation.

## Tech Stack & Libraries
*   **HTML5**: Provides semantic structuring for all pages (`index.html`, `about.html`, etc.).
*   **CSS3**: Handles all styling, responsiveness, and animations. Custom CSS variables (Design Tokens) are used extensively.
*   **JavaScript (ES6+)**: Manages API calls, state (like the shopping cart in `localStorage`), and dynamic UI updates.
*   **Google Fonts**: Uses **Plus Jakarta Sans** for headings and **Inter** for body text to give a premium, modern aesthetic.

## Folder Structure and Responsibilities

*   `index.html`: The main landing page with hero sections, categories, and testimonials.
*   `config.js`: The single source of truth for the API base URL, ensuring easy switching between local and production environments.
*   `pages/`: Contains all other HTML pages (`products.html`, `scanner.html`, `about.html`, `contact.html`).
*   `assets/css/`: Modular stylesheets.
    *   `main.css`: Global design tokens, navbar, buttons, and footer styles.
    *   `home.css`, `products.css`, `scanner.css`: Page-specific styles to keep code organized.
*   `assets/js/`: Contains all logic, split into modular folders.
    *   `api/`: Files like `apiClient.js` and `uploadApi.js` handle all `fetch` requests to the FastAPI backend.
    *   `components/`: Reusable UI scripts like `navbar.js`, `cart.js`, and `toast.js`.
    *   `pages/`: Scripts specific to a single page's functionality (e.g., `scannerPage.js` handles the drag-and-drop and AI rendering).
*   `assets/images/`: Contains all static assets, organized by room category, plus icons.

## Animations and Design System
To achieve a "wow" factor, the frontend uses a sophisticated custom design system rather than an external library like Tailwind:
*   **Glassmorphism**: The navbar and certain cards use `backdrop-filter: blur()` for a translucent, modern look.
*   **Micro-animations**: Pure CSS `transition` properties are used for hover lift effects, button scaling, and smooth rendering of the cart drawer.
*   **Layered Shadows**: Custom box-shadow tokens (`--shadow-sm` through `--shadow-xl`) give elements a 3D depth effect.
*   **Dynamic Loading**: JavaScript is used to stagger the entrance of product cards for a smooth, premium feel.

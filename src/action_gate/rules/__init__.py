from . import airline, banking, retail

BOOKS = {book.domain: book for book in (airline.book, retail.book, banking.book)}

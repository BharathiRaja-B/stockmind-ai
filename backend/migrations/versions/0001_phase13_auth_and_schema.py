"""Create the StockMind schema and add per-user ownership columns.

Revision ID: 0001_phase13
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0001_phase13"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())
    existing_indexes = {table: {item["name"] for item in inspector.get_indexes(table)}
                        for table in existing_tables}

    if 'news_articles' not in existing_tables:
        op.create_table('news_articles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('company_name', sa.String(length=255), nullable=False),
        sa.Column('title', sa.String(length=1000), nullable=False),
        sa.Column('url', sa.Text(), nullable=False),
        sa.Column('canonical_url', sa.Text(), nullable=False),
        sa.Column('title_hash', sa.String(length=64), nullable=False),
        sa.Column('source_name', sa.String(length=255), nullable=False),
        sa.Column('language', sa.String(length=32), nullable=True),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('timestamp_type', sa.String(length=32), nullable=False),
        sa.Column('retrieved_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('event_tags', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('symbol', 'canonical_url', name='uq_news_symbol_canonical_url'),
        sa.UniqueConstraint('symbol', 'title_hash', name='uq_news_symbol_title_hash')
        )
    if 'news_articles' not in existing_tables or 'ix_news_articles_published_at' not in existing_indexes.get('news_articles', set()):
        op.create_index(op.f('ix_news_articles_published_at'), 'news_articles', ['published_at'], unique=False)
    if 'news_articles' not in existing_tables or 'ix_news_articles_symbol' not in existing_indexes.get('news_articles', set()):
        op.create_index(op.f('ix_news_articles_symbol'), 'news_articles', ['symbol'], unique=False)
    if 'news_articles' not in existing_tables or 'ix_news_symbol_published' not in existing_indexes.get('news_articles', set()):
        op.create_index('ix_news_symbol_published', 'news_articles', ['symbol', 'published_at'], unique=False)
    if 'stocks' not in existing_tables:
        op.create_table('stocks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=True),
        sa.Column('exchange', sa.String(length=16), nullable=False),
        sa.Column('currency', sa.String(length=8), nullable=False),
        sa.Column('data_provider', sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('symbol', 'exchange', name='uq_stock_symbol_exchange')
        )
    if 'stocks' not in existing_tables or 'ix_stocks_exchange' not in existing_indexes.get('stocks', set()):
        op.create_index(op.f('ix_stocks_exchange'), 'stocks', ['exchange'], unique=False)
    if 'stocks' not in existing_tables or 'ix_stocks_symbol' not in existing_indexes.get('stocks', set()):
        op.create_index(op.f('ix_stocks_symbol'), 'stocks', ['symbol'], unique=False)
    if 'users' not in existing_tables:
        op.create_table('users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('email', sa.String(length=320), nullable=False),
        sa.Column('password_hash', sa.String(length=512), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
        )
    if 'users' not in existing_tables or 'ix_users_email' not in existing_indexes.get('users', set()):
        op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    if 'assistant_conversations' not in existing_tables:
        op.create_table('assistant_conversations',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )
    if 'assistant_conversations' not in existing_tables:
        op.create_index(op.f('ix_assistant_conversations_owner_id'), 'assistant_conversations', ['owner_id'], unique=False)
    if 'assistant_conversations' not in existing_tables or 'ix_assistant_conversations_updated_at' not in existing_indexes.get('assistant_conversations', set()):
        op.create_index(op.f('ix_assistant_conversations_updated_at'), 'assistant_conversations', ['updated_at'], unique=False)
    if 'backtest_results' not in existing_tables:
        op.create_table('backtest_results',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('exchange', sa.String(length=16), nullable=False),
        sa.Column('interval', sa.String(length=12), nullable=False),
        sa.Column('strategy', sa.String(length=32), nullable=False),
        sa.Column('request_config', sa.JSON(), nullable=False),
        sa.Column('metrics', sa.JSON(), nullable=False),
        sa.Column('start_timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('end_timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )
    if 'backtest_results' not in existing_tables or 'ix_backtest_results_created_at' not in existing_indexes.get('backtest_results', set()):
        op.create_index(op.f('ix_backtest_results_created_at'), 'backtest_results', ['created_at'], unique=False)
    if 'backtest_results' not in existing_tables or 'ix_backtest_results_stock_id' not in existing_indexes.get('backtest_results', set()):
        op.create_index(op.f('ix_backtest_results_stock_id'), 'backtest_results', ['stock_id'], unique=False)
    if 'backtest_results' not in existing_tables or 'ix_backtest_results_symbol' not in existing_indexes.get('backtest_results', set()):
        op.create_index(op.f('ix_backtest_results_symbol'), 'backtest_results', ['symbol'], unique=False)
    if 'market_bars' not in existing_tables:
        op.create_table('market_bars',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('interval', sa.String(length=12), nullable=False),
        sa.Column('open', sa.Numeric(precision=20, scale=6), nullable=False),
        sa.Column('high', sa.Numeric(precision=20, scale=6), nullable=False),
        sa.Column('low', sa.Numeric(precision=20, scale=6), nullable=False),
        sa.Column('close', sa.Numeric(precision=20, scale=6), nullable=False),
        sa.Column('volume', sa.Integer(), nullable=False),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('retrieved_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('data_status', sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('stock_id', 'interval', 'timestamp', name='uq_market_bar_stock_interval_time')
        )
    if 'market_bars' not in existing_tables or 'ix_market_bars_stock_interval_timestamp' not in existing_indexes.get('market_bars', set()):
        op.create_index('ix_market_bars_stock_interval_timestamp', 'market_bars', ['stock_id', 'interval', 'timestamp'], unique=False)
    if 'market_bars' not in existing_tables or 'ix_market_bars_timestamp' not in existing_indexes.get('market_bars', set()):
        op.create_index(op.f('ix_market_bars_timestamp'), 'market_bars', ['timestamp'], unique=False)
    if 'model_training_history' not in existing_tables:
        op.create_table('model_training_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), nullable=True),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('exchange', sa.String(length=16), nullable=False),
        sa.Column('model_name', sa.String(length=64), nullable=False),
        sa.Column('horizon', sa.Integer(), nullable=False),
        sa.Column('interval', sa.String(length=12), nullable=False),
        sa.Column('dataset_rows', sa.Integer(), nullable=False),
        sa.Column('training_seconds', sa.Float(), nullable=False),
        sa.Column('status', sa.String(length=24), nullable=False),
        sa.Column('eligible', sa.Boolean(), nullable=False),
        sa.Column('metrics', sa.JSON(), nullable=False),
        sa.Column('rejection_reasons', sa.JSON(), nullable=False),
        sa.Column('artifact_version', sa.String(length=160), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
        )
    if 'model_training_history' not in existing_tables or 'ix_model_training_history_created_at' not in existing_indexes.get('model_training_history', set()):
        op.create_index(op.f('ix_model_training_history_created_at'), 'model_training_history', ['created_at'], unique=False)
    if 'model_training_history' not in existing_tables or 'ix_model_training_history_model_name' not in existing_indexes.get('model_training_history', set()):
        op.create_index(op.f('ix_model_training_history_model_name'), 'model_training_history', ['model_name'], unique=False)
    if 'model_training_history' not in existing_tables or 'ix_model_training_history_symbol' not in existing_indexes.get('model_training_history', set()):
        op.create_index(op.f('ix_model_training_history_symbol'), 'model_training_history', ['symbol'], unique=False)
    if 'model_training_history' not in existing_tables or 'ix_training_symbol_horizon_created' not in existing_indexes.get('model_training_history', set()):
        op.create_index('ix_training_symbol_horizon_created', 'model_training_history', ['symbol', 'horizon', 'created_at'], unique=False)
    if 'portfolios' not in existing_tables:
        op.create_table('portfolios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=True),
        sa.Column('base_currency', sa.String(length=8), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )
    if 'portfolios' not in existing_tables or 'ix_portfolios_name' not in existing_indexes.get('portfolios', set()):
        op.create_index(op.f('ix_portfolios_name'), 'portfolios', ['name'], unique=False)
    if 'portfolios' not in existing_tables:
        op.create_index(op.f('ix_portfolios_owner_id'), 'portfolios', ['owner_id'], unique=False)
    if 'sentiment_scores' not in existing_tables:
        op.create_table('sentiment_scores',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('article_id', sa.Integer(), nullable=False),
        sa.Column('label', sa.String(length=16), nullable=False),
        sa.Column('score', sa.Float(), nullable=False),
        sa.Column('positive_terms', sa.Integer(), nullable=False),
        sa.Column('negative_terms', sa.Integer(), nullable=False),
        sa.Column('model_name', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['article_id'], ['news_articles.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )
    if 'sentiment_scores' not in existing_tables or 'ix_sentiment_scores_article_id' not in existing_indexes.get('sentiment_scores', set()):
        op.create_index(op.f('ix_sentiment_scores_article_id'), 'sentiment_scores', ['article_id'], unique=True)
    if 'stock_predictions' not in existing_tables:
        op.create_table('stock_predictions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('exchange', sa.String(length=16), nullable=False),
        sa.Column('interval', sa.String(length=12), nullable=False),
        sa.Column('horizon', sa.Integer(), nullable=False),
        sa.Column('model_name', sa.String(length=64), nullable=False),
        sa.Column('model_version', sa.String(length=180), nullable=False),
        sa.Column('reference_price', sa.Float(), nullable=False),
        sa.Column('predicted_return', sa.Float(), nullable=False),
        sa.Column('predicted_price', sa.Float(), nullable=False),
        sa.Column('direction', sa.String(length=16), nullable=False),
        sa.Column('lower_price_90', sa.Float(), nullable=True),
        sa.Column('upper_price_90', sa.Float(), nullable=True),
        sa.Column('uncertainty_return_std', sa.Float(), nullable=True),
        sa.Column('calibration_observations', sa.Integer(), nullable=False),
        sa.Column('source_data_status', sa.String(length=16), nullable=False),
        sa.Column('source_timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('diagnostics', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )
    if 'stock_predictions' not in existing_tables or 'ix_prediction_stock_horizon_created' not in existing_indexes.get('stock_predictions', set()):
        op.create_index('ix_prediction_stock_horizon_created', 'stock_predictions', ['stock_id', 'horizon', 'created_at'], unique=False)
    if 'stock_predictions' not in existing_tables or 'ix_stock_predictions_created_at' not in existing_indexes.get('stock_predictions', set()):
        op.create_index(op.f('ix_stock_predictions_created_at'), 'stock_predictions', ['created_at'], unique=False)
    if 'stock_predictions' not in existing_tables or 'ix_stock_predictions_symbol' not in existing_indexes.get('stock_predictions', set()):
        op.create_index(op.f('ix_stock_predictions_symbol'), 'stock_predictions', ['symbol'], unique=False)
    if 'assistant_messages' not in existing_tables:
        op.create_table('assistant_messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('conversation_id', sa.String(length=36), nullable=False),
        sa.Column('role', sa.String(length=16), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('context_snapshot', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['conversation_id'], ['assistant_conversations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )
    if 'assistant_messages' not in existing_tables or 'ix_assistant_messages_conversation_created' not in existing_indexes.get('assistant_messages', set()):
        op.create_index('ix_assistant_messages_conversation_created', 'assistant_messages', ['conversation_id', 'created_at'], unique=False)
    if 'assistant_messages' not in existing_tables or 'ix_assistant_messages_conversation_id' not in existing_indexes.get('assistant_messages', set()):
        op.create_index(op.f('ix_assistant_messages_conversation_id'), 'assistant_messages', ['conversation_id'], unique=False)
    if 'portfolio_transactions' not in existing_tables:
        op.create_table('portfolio_transactions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('portfolio_id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), nullable=False),
        sa.Column('side', sa.String(length=8), nullable=False),
        sa.Column('quantity', sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column('price', sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column('fees', sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column('executed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
        )
    if 'portfolio_transactions' not in existing_tables or 'ix_portfolio_transactions_executed_at' not in existing_indexes.get('portfolio_transactions', set()):
        op.create_index(op.f('ix_portfolio_transactions_executed_at'), 'portfolio_transactions', ['executed_at'], unique=False)
    if 'portfolio_transactions' not in existing_tables or 'ix_portfolio_transactions_portfolio_id' not in existing_indexes.get('portfolio_transactions', set()):
        op.create_index(op.f('ix_portfolio_transactions_portfolio_id'), 'portfolio_transactions', ['portfolio_id'], unique=False)
    if 'portfolio_transactions' not in existing_tables or 'ix_portfolio_transactions_portfolio_stock_time' not in existing_indexes.get('portfolio_transactions', set()):
        op.create_index('ix_portfolio_transactions_portfolio_stock_time', 'portfolio_transactions', ['portfolio_id', 'stock_id', 'executed_at'], unique=False)
    if 'portfolio_transactions' not in existing_tables or 'ix_portfolio_transactions_stock_id' not in existing_indexes.get('portfolio_transactions', set()):
        op.create_index(op.f('ix_portfolio_transactions_stock_id'), 'portfolio_transactions', ['stock_id'], unique=False)
    if 'trading_signals' not in existing_tables:
        op.create_table('trading_signals',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('exchange', sa.String(length=16), nullable=False),
        sa.Column('interval', sa.String(length=12), nullable=False),
        sa.Column('horizon', sa.Integer(), nullable=False),
        sa.Column('classification', sa.String(length=16), nullable=False),
        sa.Column('score', sa.Float(), nullable=False),
        sa.Column('reference_price', sa.Float(), nullable=False),
        sa.Column('entry_low', sa.Float(), nullable=True),
        sa.Column('entry_high', sa.Float(), nullable=True),
        sa.Column('stop_loss', sa.Float(), nullable=True),
        sa.Column('target_1', sa.Float(), nullable=True),
        sa.Column('target_2', sa.Float(), nullable=True),
        sa.Column('risk_reward', sa.Float(), nullable=True),
        sa.Column('rationale', sa.JSON(), nullable=False),
        sa.Column('prediction_id', sa.Integer(), nullable=True),
        sa.Column('source_timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['prediction_id'], ['stock_predictions.id'], ),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )
    if 'trading_signals' not in existing_tables or 'ix_signal_stock_horizon_created' not in existing_indexes.get('trading_signals', set()):
        op.create_index('ix_signal_stock_horizon_created', 'trading_signals', ['stock_id', 'horizon', 'created_at'], unique=False)
    if 'trading_signals' not in existing_tables or 'ix_trading_signals_symbol' not in existing_indexes.get('trading_signals', set()):
        op.create_index(op.f('ix_trading_signals_symbol'), 'trading_signals', ['symbol'], unique=False)
    if 'watchlist_items' not in existing_tables:
        op.create_table('watchlist_items',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('portfolio_id', sa.Integer(), nullable=False),
        sa.Column('stock_id', sa.Integer(), nullable=False),
        sa.Column('added_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('notes', sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['stock_id'], ['stocks.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('portfolio_id', 'stock_id', name='uq_watchlist_portfolio_stock')
        )
    if 'watchlist_items' not in existing_tables or 'ix_watchlist_items_portfolio_id' not in existing_indexes.get('watchlist_items', set()):
        op.create_index(op.f('ix_watchlist_items_portfolio_id'), 'watchlist_items', ['portfolio_id'], unique=False)
    if 'watchlist_items' not in existing_tables or 'ix_watchlist_items_stock_id' not in existing_indexes.get('watchlist_items', set()):
        op.create_index(op.f('ix_watchlist_items_stock_id'), 'watchlist_items', ['stock_id'], unique=False)
    # Upgrade Phase 1–12 installations without rewriting or deleting existing records.
    if "portfolios" in existing_tables:
        columns = {column["name"] for column in inspect(bind).get_columns("portfolios")}
        if "owner_id" not in columns:
            with op.batch_alter_table("portfolios") as batch_op:
                batch_op.add_column(sa.Column("owner_id", sa.Integer(), nullable=True))
                batch_op.create_foreign_key("fk_portfolios_owner_id_users", "users", ["owner_id"], ["id"], ondelete="CASCADE")
                batch_op.create_index("ix_portfolios_owner_id", ["owner_id"])
    if "assistant_conversations" in existing_tables:
        columns = {column["name"] for column in inspect(bind).get_columns("assistant_conversations")}
        if "owner_id" not in columns:
            with op.batch_alter_table("assistant_conversations") as batch_op:
                batch_op.add_column(sa.Column("owner_id", sa.Integer(), nullable=True))
                batch_op.create_foreign_key("fk_assistant_conversations_owner_id_users", "users", ["owner_id"], ["id"], ondelete="CASCADE")
                batch_op.create_index("ix_assistant_conversations_owner_id", ["owner_id"])


def downgrade() -> None:
    # Deliberately non-destructive: never drop users or portfolio data automatically.
    pass
